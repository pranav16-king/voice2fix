"""Pure-Python MongoDB Atlas document ORM, expression compiler, and unit-of-work session.

Zero SQL, zero SQLite, zero SQLAlchemy. Talks directly to PyMongo collections
(MongoDB Atlas in runtime, mongomock in offline tests).
"""

from __future__ import annotations

import copy
import re
from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass
from datetime import date, datetime, timezone
from typing import Any, Generic, TypeVar

from pymongo.errors import DuplicateKeyError

from app.core.mongo import next_sequence

T = TypeVar("T", bound="MongoDocument")


class DuplicateRecordError(Exception):
    """Raised on unique constraint / duplicate key violation in MongoDB."""


class StaleDocumentError(Exception):
    """Raised when optimistic-locking version check fails on MongoDB update."""


class _UnsetType:
    pass


_UNSET = _UnsetType()


def utc_now() -> datetime:
    """Return timezone-aware UTC timestamp."""
    return datetime.now(timezone.utc)


def coerce_utc_datetime(val: Any) -> datetime | None:
    if val is None:
        return None
    if isinstance(val, datetime):
        return val if val.tzinfo is not None else val.replace(tzinfo=timezone.utc)
    if isinstance(val, date):
        return datetime(val.year, val.month, val.day, tzinfo=timezone.utc)
    if isinstance(val, str):
        raw = val.strip()
        if not raw:
            return None
        try:
            dt = datetime.fromisoformat(raw.replace("Z", "+00:00"))
            return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)
        except ValueError:
            return None
    return None


def coerce_date(val: Any) -> date | None:
    if val is None:
        return None
    if isinstance(val, datetime):
        return val.date()
    if isinstance(val, date):
        return val
    if isinstance(val, str):
        raw = val.strip()
        if not raw:
            return None
        try:
            return date.fromisoformat(raw[:10])
        except ValueError:
            dt = coerce_utc_datetime(raw)
            return dt.date() if dt else None
    return None


def _storage_value(val: Any, ftype: str) -> Any:
    """Convert Python values into clean BSON-safe MongoDB representations."""
    if val is None:
        return None
    if ftype == "datetime":
        dt = coerce_utc_datetime(val)
        return dt if dt is not None else val
    if ftype == "date":
        d = coerce_date(val)
        return d.isoformat() if d is not None else None
    if ftype == "bool":
        return bool(val)
    if ftype == "int":
        return int(val)
    if ftype == "float":
        return float(val)
    if ftype == "json":
        return copy.deepcopy(val)
    return val


def _python_value(val: Any, ftype: str) -> Any:
    """Convert MongoDB values (including legacy ISO date strings) into typed Python values."""
    if val is None:
        return None
    if ftype == "datetime":
        return coerce_utc_datetime(val)
    if ftype == "date":
        return coerce_date(val)
    if ftype == "bool":
        return bool(val)
    if ftype == "int":
        try:
            return int(val)
        except (TypeError, ValueError):
            return 0
    if ftype == "float":
        try:
            return float(val)
        except (TypeError, ValueError):
            return 0.0
    if ftype == "str":
        return str(val)
    if ftype == "json":
        return copy.deepcopy(val)
    return val


def _like_to_regex(pattern: str) -> re.Pattern[str]:
    parts: list[str] = ["^"]
    for ch in pattern:
        if ch == "%":
            parts.append(".*")
        elif ch == "_":
            parts.append(".")
        else:
            parts.append(re.escape(ch))
    parts.append("$")
    return re.compile("".join(parts), re.DOTALL)


def _norm_cmp_val(val: Any) -> Any:
    """Normalize datetimes/dates/strings for consistent ordering and equality across legacy Atlas docs."""
    if isinstance(val, datetime):
        return val if val.tzinfo is not None else val.replace(tzinfo=timezone.utc)
    if isinstance(val, date):
        return datetime(val.year, val.month, val.day, tzinfo=timezone.utc)
    return val


def _coerce_for_field_cmp(field_type: str | None, val: Any) -> Any:
    if val is None:
        return None
    if field_type == "datetime":
        return coerce_utc_datetime(val)
    if field_type == "date":
        return coerce_date(val)
    return val


# ---------------------------------------------------------------------------
# Expressions & Sort specs
# ---------------------------------------------------------------------------


class Expr:
    def __and__(self, other: "Expr") -> "BoolExpr":
        return BoolExpr("and", [self, other])

    def __or__(self, other: "Expr") -> "BoolExpr":
        return BoolExpr("or", [self, other])

    def __invert__(self) -> "NotExpr":
        return NotExpr(self)

    def eval(self, doc: dict[str, Any]) -> bool:
        raise NotImplementedError

    def to_mongo(self) -> dict[str, Any] | None:
        return None


@dataclass(frozen=True)
class SortSpec:
    field: str
    direction: int  # 1 asc, -1 desc
    field_type: str | None = None


@dataclass(frozen=True)
class FuncExpr:
    fn: str
    arg: Any = None
    alias: str | None = None

    def label(self, name: str) -> "FuncExpr":
        return FuncExpr(self.fn, self.arg, name)


class _FuncNamespace:
    @staticmethod
    def count(arg: Any = None) -> FuncExpr:
        return FuncExpr("count", arg)

    @staticmethod
    def lower(arg: Any) -> FuncExpr:
        return FuncExpr("lower", arg)

    @staticmethod
    def upper(arg: Any) -> FuncExpr:
        return FuncExpr("upper", arg)

    @staticmethod
    def coalesce(*args: Any) -> FuncExpr:
        return FuncExpr("coalesce", args)

    @staticmethod
    def sum(arg: Any) -> FuncExpr:
        return FuncExpr("sum", arg)


func = _FuncNamespace()


class CompareExpr(Expr):
    def __init__(self, field: "FieldRef", op: str, value: Any) -> None:
        self.field = field
        self.op = op
        self.value = value

    def eval(self, doc: dict[str, Any]) -> bool:
        raw = doc.get(self.field.name)
        ft = self.field.ftype
        left = _coerce_for_field_cmp(ft, raw)
        op = self.op
        if op == "is":
            if self.value is None:
                return left is None
            return left is self.value or (isinstance(self.value, bool) and bool(left) is self.value)
        if op == "isnot":
            if self.value is None:
                return left is not None
            return not (isinstance(self.value, bool) and bool(left) is self.value) and left is not self.value
        if op == "in":
            vals = [_coerce_for_field_cmp(ft, v) for v in self.value]
            return left in vals
        if op == "notin":
            vals = [_coerce_for_field_cmp(ft, v) for v in self.value]
            return left not in vals
        if op == "like":
            return isinstance(raw, str) and bool(_like_to_regex(str(self.value)).match(raw))
        if op == "ilike":
            pat = re.compile(_like_to_regex(str(self.value)).pattern, re.DOTALL | re.IGNORECASE)
            return isinstance(raw, str) and bool(pat.match(raw))
        right = _coerce_for_field_cmp(ft, self.value)
        if op == "==":
            return left == right
        if op == "!=":
            return left != right
        if left is None or right is None:
            return False
        try:
            if op == "<":
                return left < right
            if op == "<=":
                return left <= right
            if op == ">":
                return left > right
            if op == ">=":
                return left >= right
        except TypeError:
            return str(left) < str(right) if op == "<" else False
        return False

    def to_mongo(self) -> dict[str, Any] | None:
        # Legacy mirrored Atlas docs may store datetimes/dates as ISO strings; evaluate in Python for date fields
        # so queries match both BSON Date and ISO string transparently.
        if self.field.ftype in {"datetime", "date"} and self.op not in {"is", "isnot"}:
            return None
        name = self.field.name
        val = self.value
        if self.op == "==":
            return {name: val}
        if self.op == "!=":
            return {name: {"$ne": val}}
        if self.op == "is":
            return {name: None} if val is None else {name: bool(val)}
        if self.op == "isnot":
            return {name: {"$ne": None}} if val is None else {name: {"$ne": bool(val)}}
        if self.op == "in":
            return {name: {"$in": list(val)}}
        if self.op == "notin":
            return {name: {"$nin": list(val)}}
        if self.op == "<":
            return {name: {"$lt": val}}
        if self.op == "<=":
            return {name: {"$lte": val}}
        if self.op == ">":
            return {name: {"$gt": val}}
        if self.op == ">=":
            return {name: {"$gte": val}}
        if self.op == "like":
            rx = _like_to_regex(str(val)).pattern
            return {name: {"$regex": rx}}
        if self.op == "ilike":
            rx = _like_to_regex(str(val)).pattern
            return {name: {"$regex": rx, "$options": "i"}}
        return None


class BoolExpr(Expr):
    def __init__(self, op: str, exprs: list[Expr]) -> None:
        self.op = op
        self.exprs = exprs

    def eval(self, doc: dict[str, Any]) -> bool:
        if self.op == "and":
            return all(e.eval(doc) for e in self.exprs)
        return any(e.eval(doc) for e in self.exprs)

    def to_mongo(self) -> dict[str, Any] | None:
        compiled = [e.to_mongo() for e in self.exprs]
        if any(c is None for c in compiled):
            return None
        key = "$and" if self.op == "and" else "$or"
        return {key: compiled}


class NotExpr(Expr):
    def __init__(self, inner: Expr) -> None:
        self.inner = inner

    def eval(self, doc: dict[str, Any]) -> bool:
        return not self.inner.eval(doc)


def or_(*exprs: Expr) -> Expr:
    return BoolExpr("or", list(exprs))


def desc(field: "FieldRef | str") -> SortSpec:
    if isinstance(field, FieldRef):
        return field.desc()
    return SortSpec(field, -1)


def asc(field: "FieldRef | str") -> SortSpec:
    if isinstance(field, FieldRef):
        return field.asc()
    return SortSpec(field, 1)


# ---------------------------------------------------------------------------
# Field Descriptor & MongoDocument Base
# ---------------------------------------------------------------------------


class FieldRef:
    """Class-level field descriptor enabling Model.field == val expressions."""

    def __init__(
        self,
        name: str,
        ftype: str = "any",
        *,
        default: Any = None,
        default_factory: Callable[[], Any] | None = None,
        onupdate: Callable[[], Any] | None = None,
        primary_key: bool = False,
        autoincrement: bool = False,
        nullable: bool = True,
    ) -> None:
        self.name = name
        self.key = name
        self.ftype = ftype
        self.default = default
        self.default_factory = default_factory
        self.onupdate = onupdate
        self.primary_key = primary_key
        self.autoincrement = autoincrement
        self.nullable = nullable
        self.model: type[MongoDocument] | None = None

    def make_default(self) -> Any:
        if self.default_factory is not None:
            return self.default_factory()
        if callable(self.default):
            return self.default()
        if isinstance(self.default, (dict, list)):
            return copy.deepcopy(self.default)
        return self.default

    def label(self, _name: str) -> "FieldRef":
        return self

    def asc(self) -> SortSpec:
        return SortSpec(self.name, 1, self.ftype)

    def desc(self) -> SortSpec:
        return SortSpec(self.name, -1, self.ftype)

    def __eq__(self, other: Any) -> CompareExpr:  # type: ignore[override]
        return CompareExpr(self, "==", other)

    def __ne__(self, other: Any) -> CompareExpr:  # type: ignore[override]
        return CompareExpr(self, "!=", other)

    def __lt__(self, other: Any) -> CompareExpr:
        return CompareExpr(self, "<", other)

    def __le__(self, other: Any) -> CompareExpr:
        return CompareExpr(self, "<=", other)

    def __gt__(self, other: Any) -> CompareExpr:
        return CompareExpr(self, ">", other)

    def __ge__(self, other: Any) -> CompareExpr:
        return CompareExpr(self, ">=", other)

    def in_(self, values: Iterable[Any]) -> CompareExpr:
        return CompareExpr(self, "in", list(values))

    def notin_(self, values: Iterable[Any]) -> CompareExpr:
        return CompareExpr(self, "notin", list(values))

    def is_(self, value: Any) -> CompareExpr:
        return CompareExpr(self, "is", value)

    def isnot(self, value: Any) -> CompareExpr:
        return CompareExpr(self, "isnot", value)

    def like(self, pattern: str) -> CompareExpr:
        return CompareExpr(self, "like", pattern)

    def ilike(self, pattern: str) -> CompareExpr:
        return CompareExpr(self, "ilike", pattern)

    def between(self, low: Any, high: Any) -> BoolExpr:
        return (self >= low) & (self <= high)

    def __get__(self, obj: Any, objtype: type | None = None) -> Any:
        if obj is None:
            return self
        return obj._values.get(self.name)

    def __set__(self, obj: Any, value: Any) -> None:
        obj._values[self.name] = value


def field(
    ftype: str = "any",
    *,
    default: Any = None,
    default_factory: Callable[[], Any] | None = None,
    onupdate: Callable[[], Any] | None = None,
    primary_key: bool = False,
    autoincrement: bool = False,
    nullable: bool = True,
) -> Any:
    return FieldRef(
        "",
        ftype,
        default=default,
        default_factory=default_factory,
        onupdate=onupdate,
        primary_key=primary_key,
        autoincrement=autoincrement,
        nullable=nullable,
    )


class _MongoDocumentMeta(type):
    def __new__(mcs, name: str, bases: tuple[type, ...], namespace: dict[str, Any]) -> type:
        fields: dict[str, FieldRef] = {}
        for base in bases:
            fields.update(getattr(base, "__fields__", {}))
        for k, v in namespace.items():
            if isinstance(v, FieldRef):
                v.name = k
                v.key = k
                fields[k] = v
        cls = super().__new__(mcs, name, bases, namespace)
        cls.__fields__ = fields  # type: ignore[attr-defined]
        for ref in fields.values():
            ref.model = cls  # type: ignore[assignment]
        if not getattr(cls, "__pk__", None):
            pk_candidates = [k for k, f in fields.items() if f.primary_key]
            if pk_candidates:
                cls.__pk__ = pk_candidates[0]  # type: ignore[attr-defined]
        return cls


class MongoDocument(metaclass=_MongoDocumentMeta):
    """Base class for every MongoDB Atlas collection document."""

    __collection__: str = ""
    __pk__: str = ""
    __auto_int_pk__: bool = False
    __immutable__: bool = False
    __version_col__: str | None = None
    __geo_fields__: tuple[str, str] | None = None
    __unique_fields__: tuple[tuple[str, ...], ...] = ()
    __fields__: dict[str, FieldRef] = {}

    def __init__(self, **kwargs: Any) -> None:
        self._values: dict[str, Any] = {}
        self._extra: dict[str, Any] = {}
        self._is_persisted: bool = False
        for name, ref in self.__fields__.items():
            if name in kwargs:
                self._values[name] = kwargs[name]
            else:
                self._values[name] = ref.make_default()
        for k, v in kwargs.items():
            if k not in self.__fields__:
                self._extra[k] = v

    @classmethod
    def from_mongo_doc(cls: type[T], doc: dict[str, Any]) -> T:
        obj = cls.__new__(cls)
        obj._values = {}
        obj._extra = {}
        obj._is_persisted = True
        for name, ref in cls.__fields__.items():
            if name in doc:
                obj._values[name] = _python_value(doc[name], ref.ftype)
            else:
                obj._values[name] = ref.make_default()
        for k, v in doc.items():
            if k != "_id" and k not in cls.__fields__:
                obj._extra[k] = v
        # Ensure pk falls back to _id if legacy Atlas doc only had _id
        pk_name = cls.__pk__
        if pk_name and obj._values.get(pk_name) is None and "_id" in doc:
            obj._values[pk_name] = _python_value(doc["_id"], cls.__fields__[pk_name].ftype)
        return obj

    def to_mongo_doc(self, *, include_extra: bool = True) -> dict[str, Any]:
        doc: dict[str, Any] = copy.deepcopy(self._extra) if include_extra else {}
        for name, ref in self.__fields__.items():
            doc[name] = _storage_value(self._values.get(name), ref.ftype)
        pk_val = doc.get(self.__pk__)
        if pk_val is not None:
            doc["_id"] = str(pk_val) if not isinstance(pk_val, int) else pk_val
        # Normalized derived fields
        if self.__collection__ == "users":
            em = str(doc.get("email") or "").strip().lower()
            doc["email"] = em
            doc["normalized_email"] = em
            mob = doc.get("mobile_number")
            if mob:
                doc["normalized_mobile"] = str(mob).strip()
            else:
                doc.pop("normalized_mobile", None)
        elif self.__collection__ == "password_reset_tokens":
            em = str(doc.get("email") or "").strip().lower()
            doc["email"] = em
            doc["normalized_email"] = em
        # Attach GeoJSON Point when coordinates are valid
        if self.__geo_fields__:
            lat_k, lng_k = self.__geo_fields__
            lat, lng = doc.get(lat_k), doc.get(lng_k)
            try:
                if lat is not None and lng is not None:
                    lat_f, lng_f = float(lat), float(lng)
                    if -90.0 <= lat_f <= 90.0 and -180.0 <= lng_f <= 180.0:
                        doc["location_geo"] = {"type": "Point", "coordinates": [lng_f, lat_f]}
                    else:
                        doc.pop("location_geo", None)
            except (TypeError, ValueError):
                pass
        return doc

    def pk_value(self) -> Any:
        return self._values.get(self.__pk__)


# ---------------------------------------------------------------------------
# Query Object
# ---------------------------------------------------------------------------


class MongoQuery:
    def __init__(self, session: "MongoSession", targets: tuple[Any, ...]) -> None:
        self._session = session
        self._targets = targets
        self._model = self._infer_model(targets)
        self._filters: list[Expr] = []
        self._order_by: list[SortSpec] = []
        self._offset: int = 0
        self._limit: int | None = None
        self._distinct: bool = False
        self._group_by: list[FieldRef] = []

    @staticmethod
    def _infer_model(targets: tuple[Any, ...]) -> type[MongoDocument]:
        first = targets[0]
        if isinstance(first, type) and issubclass(first, MongoDocument):
            return first
        if isinstance(first, FieldRef) and first.model is not None:
            return first.model
        if isinstance(first, FuncExpr) and isinstance(first.arg, FieldRef) and first.arg.model is not None:
            return first.arg.model
        raise ValueError(f"Cannot infer MongoDocument model from query targets: {targets!r}")

    def _clone(self, targets: tuple[Any, ...] | None = None) -> "MongoQuery":
        clone = MongoQuery(self._session, self._targets if targets is None else targets)
        clone._model = self._model
        clone._filters = list(self._filters)
        clone._order_by = list(self._order_by)
        clone._offset = self._offset
        clone._limit = self._limit
        clone._distinct = self._distinct
        clone._group_by = list(self._group_by)
        return clone

    def filter(self, *criteria: Any) -> "MongoQuery":
        clone = self._clone()
        for c in criteria:
            if c is None:
                continue
            if isinstance(c, Expr):
                clone._filters.append(c)
            elif isinstance(c, bool):
                if not c:
                    clone._filters.append(BoolExpr("or", []))
        return clone

    def filter_by(self, **kwargs: Any) -> "MongoQuery":
        clone = self._clone()
        for k, v in kwargs.items():
            ref = clone._model.__fields__.get(k)
            if ref is None:
                raise AttributeError(f"{clone._model.__name__} has no field {k!r}")
            clone._filters.append(ref == v)
        return clone

    def order_by(self, *specs: Any) -> "MongoQuery":
        clone = self._clone()
        for sp in specs:
            if isinstance(sp, SortSpec):
                clone._order_by.append(sp)
            elif isinstance(sp, FieldRef):
                clone._order_by.append(sp.asc())
        return clone

    def offset(self, n: int) -> "MongoQuery":
        clone = self._clone()
        clone._offset = max(0, int(n))
        return clone

    def limit(self, n: int) -> "MongoQuery":
        clone = self._clone()
        clone._limit = max(0, int(n))
        return clone

    def distinct(self) -> "MongoQuery":
        clone = self._clone()
        clone._distinct = True
        return clone

    def group_by(self, *cols: Any) -> "MongoQuery":
        clone = self._clone()
        for c in cols:
            if isinstance(c, FieldRef):
                clone._group_by.append(c)
        return clone

    def with_entities(self, *targets: Any) -> "MongoQuery":
        return self._clone(targets)

    def _split_filters(self) -> tuple[dict[str, Any], list[Expr]]:
        mongo_clauses: list[dict[str, Any]] = []
        py_clauses: list[Expr] = []
        for expr in self._filters:
            compiled = expr.to_mongo()
            if compiled is not None:
                mongo_clauses.append(compiled)
            else:
                py_clauses.append(expr)
        if not mongo_clauses:
            mongo_filter: dict[str, Any] = {}
        elif len(mongo_clauses) == 1:
            mongo_filter = mongo_clauses[0]
        else:
            mongo_filter = {"$and": mongo_clauses}
        return mongo_filter, py_clauses

    def _fetch_docs(self) -> list[dict[str, Any]]:
        coll = self._session._db[self._model.__collection__]
        mongo_filter, py_clauses = self._split_filters()
        col_name = self._model.__collection__
        deleted_pks = self._session._deleted_pks.get(col_name, set())
        pending_new_docs = [
            obj.to_mongo_doc()
            for obj in self._session._new
            if obj.__collection__ == col_name
        ]
        has_dirty_for_coll = any(
            c == col_name and self._session._is_obj_dirty(obj, snap)
            for (c, _key), (obj, snap) in self._session._loaded.items()
        )
        is_pure_agg = any(isinstance(t, FuncExpr) and t.fn in {"count", "sum"} for t in self._targets)
        can_push_limit = (
            self._limit is not None
            and not py_clauses
            and not self._group_by
            and not self._distinct
            and not is_pure_agg
            and not has_dirty_for_coll
            and (not self._order_by or all(sp.direction < 0 for sp in self._order_by))
        )

        skip_py_slice = False
        if can_push_limit and self._limit == 0:
            raw_cursor: Any = []
            skip_py_slice = True
        else:
            cursor = coll.find(mongo_filter)
            if can_push_limit:
                if self._order_by:
                    cursor = cursor.sort([(sp.field, sp.direction) for sp in self._order_by])
                if self._offset and not pending_new_docs and not deleted_pks:
                    cursor = cursor.skip(self._offset).limit(self._limit)
                    skip_py_slice = True
                else:
                    fetch_n = self._offset + self._limit + len(deleted_pks)
                    if fetch_n > 0:
                        cursor = cursor.limit(fetch_n)
            raw_cursor = cursor

        # Merge unflushed session changes cleanly so read-your-writes works within a session!
        docs_by_pk: dict[Any, dict[str, Any]] = {}
        for raw_doc in raw_cursor:
            pk_val = raw_doc.get(self._model.__pk__)
            if pk_val is None:
                pk_val = raw_doc.get("_id")
            if pk_val is not None and pk_val in deleted_pks:
                continue
            key = str(pk_val)
            docs_by_pk[key] = raw_doc

        # Overlay pending new / dirty objects for this collection
        for obj in self._session._new:
            if obj.__collection__ == col_name:
                d = obj.to_mongo_doc()
                key = str(d.get(self._model.__pk__) or id(obj))
                docs_by_pk[key] = d
        for (c, key), (obj, snap) in self._session._loaded.items():
            if c == col_name and self._session._is_obj_dirty(obj, snap):
                docs_by_pk[str(key)] = obj.to_mongo_doc()

        # Apply any expressions that could not compile directly (e.g. legacy string dates, NotExpr)
        results: list[dict[str, Any]] = []
        for d in docs_by_pk.values():
            if all(e.eval(d) for e in self._filters):
                results.append(d)

        if self._order_by:
            for sp in reversed(self._order_by):
                ft = sp.field_type or (
                    self._model.__fields__[sp.field].ftype if sp.field in self._model.__fields__ else None
                )
                reverse = sp.direction < 0

                def _sort_key(item: dict[str, Any], _f: str = sp.field, _ft: str | None = ft) -> tuple[int, Any]:
                    v = _coerce_for_field_cmp(_ft, item.get(_f))
                    if v is None:
                        return (1, "")
                    v = _norm_cmp_val(v)
                    return (0, v)

                try:
                    results.sort(key=_sort_key, reverse=reverse)
                except TypeError:
                    results.sort(key=lambda item, _f=sp.field: str(item.get(_f) or ""), reverse=reverse)

        if not skip_py_slice and not self._group_by and not self._distinct and not is_pure_agg:
            if self._offset:
                results = results[self._offset :]
            if self._limit is not None:
                results = results[: self._limit]

        return results

    def _materialize_model(self, doc: dict[str, Any]) -> Any:
        return self._session._attach_loaded(self._model, doc)

    def _extract_col(self, doc: dict[str, Any], target: Any) -> Any:
        if isinstance(target, type) and issubclass(target, MongoDocument):
            return self._materialize_model(doc)
        if isinstance(target, FieldRef):
            return _python_value(doc.get(target.name), target.ftype)
        if isinstance(target, FuncExpr):
            return _eval_func_single(target, doc)
        raise ValueError(f"Unsupported query target: {target!r}")

    def all(self) -> list[Any]:
        docs = self._fetch_docs()

        # Pure aggregate without group_by: e.g. db.query(func.count(Ticket.ticket_id))
        if not self._group_by and any(isinstance(t, FuncExpr) and t.fn in {"count", "sum"} for t in self._targets):
            row = tuple(_eval_func_agg(t, docs) for t in self._targets)
            return [row]

        if self._group_by:
            buckets: dict[tuple[Any, ...], list[dict[str, Any]]] = {}
            for d in docs:
                key = tuple(_python_value(d.get(g.name), g.ftype) for g in self._group_by)
                buckets.setdefault(key, []).append(d)
            out: list[Any] = []
            for key_vals, group_docs in buckets.items():
                row_vals = []
                for t in self._targets:
                    if isinstance(t, FuncExpr):
                        row_vals.append(_eval_func_agg(t, group_docs))
                    elif isinstance(t, FieldRef):
                        idx = [g.name for g in self._group_by].index(t.name)
                        row_vals.append(key_vals[idx])
                    else:
                        row_vals.append(self._extract_col(group_docs[0], t))
                out.append(tuple(row_vals))
            if self._offset:
                out = out[self._offset :]
            if self._limit is not None:
                out = out[: self._limit]
            return out

        if len(self._targets) == 1 and isinstance(self._targets[0], type) and issubclass(self._targets[0], MongoDocument):
            return [self._materialize_model(d) for d in docs]

        rows = [tuple(self._extract_col(d, t) for t in self._targets) for d in docs]
        if self._distinct:
            seen: set[Any] = set()
            deduped: list[Any] = []
            for r in rows:
                hashable = tuple(
                    tuple(x) if isinstance(x, list) else x for x in r
                )
                if hashable not in seen:
                    seen.add(hashable)
                    deduped.append(r)
            rows = deduped
            if self._offset:
                rows = rows[self._offset :]
            if self._limit is not None:
                rows = rows[: self._limit]
        return rows

    def first(self) -> Any:
        prev_limit = self._limit
        if not self._group_by and not self._distinct and not any(isinstance(t, FuncExpr) for t in self._targets):
            self._limit = 1
        try:
            items = self.all()
        finally:
            self._limit = prev_limit
        return items[0] if items else None

    def one(self) -> Any:
        items = self.all()
        if len(items) != 1:
            raise ValueError(f"Expected 1 row, found {len(items)}")
        return items[0]

    def one_or_none(self) -> Any:
        items = self.all()
        if len(items) > 1:
            raise ValueError(f"Expected at most 1 row, found {len(items)}")
        return items[0] if items else None

    def scalar(self) -> Any:
        first_item = self.first()
        if first_item is None:
            return None
        if isinstance(first_item, tuple):
            return first_item[0]
        return first_item

    def count(self) -> int:
        # Fast direct MongoDB count when no Python-only filters or unflushed session objects interfere
        col_name = self._model.__collection__
        has_pending = any(o.__collection__ == col_name for o in self._session._new) or any(
            c == col_name for c, _ in self._session._loaded
        ) or bool(self._session._deleted_pks.get(col_name))
        if not has_pending and not self._distinct and not self._group_by:
            mongo_filter, py_clauses = self._split_filters()
            if not py_clauses:
                return int(self._session._db[col_name].count_documents(mongo_filter))
        return len(self.all())

    def delete(self) -> int:
        if self._model.__immutable__:
            raise ValueError(f"{self._model.__collection__} is append-only")
        docs = self._fetch_docs()
        pk_name = self._model.__pk__
        pks = [d.get(pk_name) if d.get(pk_name) is not None else d.get("_id") for d in docs]
        if not pks:
            return 0
        coll = self._session._db[self._model.__collection__]
        for pk in pks:
            self._session._deleted_pks.setdefault(self._model.__collection__, set()).add(pk)
            self._session._loaded.pop((self._model.__collection__, str(pk)), None)
            coll.delete_one({"_id": pk if isinstance(pk, int) else str(pk)})
        return len(pks)

    def __iter__(self) -> Iterator[Any]:
        return iter(self.all())


def _eval_func_single(fn_expr: FuncExpr, doc: dict[str, Any]) -> Any:
    if fn_expr.fn == "lower":
        val = doc.get(fn_expr.arg.name) if isinstance(fn_expr.arg, FieldRef) else fn_expr.arg
        return str(val or "").lower()
    if fn_expr.fn == "upper":
        val = doc.get(fn_expr.arg.name) if isinstance(fn_expr.arg, FieldRef) else fn_expr.arg
        return str(val or "").upper()
    if fn_expr.fn == "coalesce":
        for a in fn_expr.arg:
            v = doc.get(a.name) if isinstance(a, FieldRef) else a
            if v is not None:
                return v
        return None
    raise ValueError(f"Unsupported scalar func: {fn_expr.fn}")


def _eval_func_agg(target: Any, docs: list[dict[str, Any]]) -> Any:
    if not isinstance(target, FuncExpr):
        if isinstance(target, FieldRef) and docs:
            return _python_value(docs[0].get(target.name), target.ftype)
        return None
    if target.fn == "count":
        if target.arg is None:
            return len(docs)
        if isinstance(target.arg, FieldRef):
            return sum(1 for d in docs if d.get(target.arg.name) is not None)
        return len(docs)
    if target.fn == "sum":
        total = 0
        for d in docs:
            if isinstance(target.arg, FieldRef):
                v = d.get(target.arg.name)
                if v is not None:
                    total += v
        return total
    raise ValueError(f"Unsupported aggregate func: {target.fn}")


# ---------------------------------------------------------------------------
# Unit-of-work MongoSession
# ---------------------------------------------------------------------------


_FLUSH_HOOKS: list[Callable[["MongoSession"], None]] = []
_COMMIT_HOOKS: list[Callable[["MongoSession"], None]] = []


def register_flush_hook(fn: Callable[["MongoSession"], None]) -> None:
    if fn not in _FLUSH_HOOKS:
        _FLUSH_HOOKS.append(fn)


def unregister_flush_hook(fn: Callable[["MongoSession"], None]) -> None:
    if fn in _FLUSH_HOOKS:
        _FLUSH_HOOKS.remove(fn)


def register_commit_hook(fn: Callable[["MongoSession"], None]) -> None:
    if fn not in _COMMIT_HOOKS:
        _COMMIT_HOOKS.append(fn)


def unregister_commit_hook(fn: Callable[["MongoSession"], None]) -> None:
    if fn in _COMMIT_HOOKS:
        _COMMIT_HOOKS.remove(fn)


class MongoSession:
    """MongoDB Atlas-backed unit-of-work session with identity map and immutability guards."""

    def __init__(self, db: Any) -> None:
        self._db = db
        self._new: list[MongoDocument] = []
        self._loaded: dict[tuple[str, str], tuple[MongoDocument, dict[str, Any]]] = {}
        self._deleted_pks: dict[str, set[Any]] = {}
        self._has_uncommitted_writes: bool = False
        self.info: dict[str, Any] = {}

    @property
    def mongo_db(self) -> Any:
        return self._db

    @property
    def new(self) -> list[MongoDocument]:
        return list(self._new)

    @property
    def dirty(self) -> list[MongoDocument]:
        changed: list[MongoDocument] = []
        for obj, snap in self._loaded.values():
            if obj.to_mongo_doc() != snap:
                changed.append(obj)
        return changed

    def in_transaction(self) -> bool:
        return self._has_uncommitted_writes or bool(self._new) or bool(self.dirty)

    def _attach_loaded(self, model: type[T], doc: dict[str, Any]) -> T:
        pk_name = model.__pk__
        raw_pk = doc.get(pk_name) if doc.get(pk_name) is not None else doc.get("_id")
        key = (model.__collection__, str(raw_pk))
        existing = self._loaded.get(key)
        if existing is not None:
            return existing[0]  # type: ignore[return-value]
        obj = model.from_mongo_doc(doc)
        self._loaded[key] = (obj, copy.deepcopy(obj.to_mongo_doc()))
        return obj

    def get(self, model: type[T], pk: Any) -> T | None:
        if pk is None:
            return None
        key = (model.__collection__, str(pk))
        existing = self._loaded.get(key)
        if existing is not None:
            return existing[0]  # type: ignore[return-value]
        for obj in self._new:
            if obj.__collection__ == model.__collection__ and str(obj.pk_value()) == str(pk):
                return obj  # type: ignore[return-value]
        coll = self._db[model.__collection__]
        pk_lookup = pk if isinstance(pk, int) else str(pk)
        doc = coll.find_one({"$or": [{model.__pk__: pk}, {"_id": pk_lookup}]})
        if doc is None:
            return None
        return self._attach_loaded(model, doc)

    def query(self, *targets: Any) -> MongoQuery:
        return MongoQuery(self, targets)

    def latest_by(
        self,
        model: type[T],
        group_field: str,
        values: list[Any] | set[Any] | tuple[Any, ...],
        *,
        key_field: str,
        extra_match: dict[str, Any] | None = None,
    ) -> dict[Any, T]:
        """Fetch at most 1 newest document per group_field via MongoDB $sort+$group aggregation."""
        vals = [v for v in dict.fromkeys(values) if v is not None]
        if not vals:
            return {}
        col_name = model.__collection__
        match_stage: dict[str, Any] = {group_field: {"$in": vals}}
        if extra_match:
            match_stage.update(extra_match)
        pipeline = [
            {"$match": match_stage},
            {"$sort": {group_field: 1, "created_at": -1, key_field: -1}},
            {"$group": {"_id": f"${group_field}", "doc": {"$first": "$$ROOT"}}},
        ]
        out: dict[Any, T] = {}
        coll = self._db[col_name]
        for row in coll.aggregate(pipeline):
            doc = row.get("doc")
            if isinstance(doc, dict):
                out[row["_id"]] = self._attach_loaded(model, doc)
        # Overlay any pending unflushed inserts/dirty records for exact read-your-writes
        pending_objs = [o for o in self._new if o.__collection__ == col_name]
        pending_objs.extend(
            o for (c, _k), (o, snap) in self._loaded.items() if c == col_name and self._is_obj_dirty(o, snap)
        )
        for obj in pending_objs:
            doc = obj.to_mongo_doc()
            gv = doc.get(group_field)
            if gv not in vals:
                continue
            if extra_match:
                ok = True
                for ek, ev in extra_match.items():
                    if isinstance(ev, dict) and "$in" in ev:
                        ok = doc.get(ek) in ev["$in"]
                    else:
                        ok = doc.get(ek) == ev
                    if not ok:
                        break
                if not ok:
                    continue
            cur = out.get(gv)
            if cur is None:
                out[gv] = obj  # type: ignore[assignment]
            else:
                cur_doc = cur.to_mongo_doc()
                new_key = (
                    _norm_cmp_val(coerce_utc_datetime(doc.get("created_at")) or datetime.min.replace(tzinfo=timezone.utc)),
                    str(doc.get(key_field) or ""),
                )
                old_key = (
                    _norm_cmp_val(coerce_utc_datetime(cur_doc.get("created_at")) or datetime.min.replace(tzinfo=timezone.utc)),
                    str(cur_doc.get(key_field) or ""),
                )
                if new_key >= old_key:
                    out[gv] = obj  # type: ignore[assignment]
        return out

    def add(self, obj: MongoDocument) -> None:
        if obj._is_persisted:
            return
        if obj not in self._new:
            self._new.append(obj)

    def add_all(self, objs: Iterable[MongoDocument]) -> None:
        for obj in objs:
            self.add(obj)

    def _check_unique(self, obj: MongoDocument, doc: dict[str, Any], *, is_insert: bool) -> None:
        if not obj.__unique_fields__ or self.info.get("bulk_unique_prechecked"):
            return
        coll = self._db[obj.__collection__]
        my_id = doc.get("_id")
        for col_tuple in obj.__unique_fields__:
            flt: dict[str, Any] = {}
            skip = False
            for c in col_tuple:
                v = doc.get(c)
                if v is None:
                    skip = True
                    break
                flt[c] = v
            if skip:
                continue
            existing = coll.find_one(flt, {"_id": 1})
            if existing is not None and (is_insert or existing.get("_id") != my_id):
                raise DuplicateRecordError(
                    f"Duplicate value on {obj.__collection__}.{col_tuple}: {flt}"
                )

    def _flush_insert(self, obj: MongoDocument) -> None:
        coll = self._db[obj.__collection__]
        if obj.__auto_int_pk__ and obj.pk_value() is None:
            seq = next_sequence(self._db, f"pk:{obj.__collection__}")
            obj._values[obj.__pk__] = seq
        doc = obj.to_mongo_doc()
        self._check_unique(obj, doc, is_insert=True)
        try:
            coll.insert_one(doc)
        except DuplicateKeyError as exc:
            raise DuplicateRecordError(f"Duplicate key in {obj.__collection__}: {exc}") from exc
        obj._is_persisted = True
        pk_key = str(doc.get(obj.__pk__) if doc.get(obj.__pk__) is not None else doc.get("_id"))
        self._loaded[(obj.__collection__, pk_key)] = (obj, copy.deepcopy(doc))

    def _flush_update(self, obj: MongoDocument, snap: dict[str, Any]) -> None:
        # Apply onupdate timestamps only when fields actually changed
        cur_doc = obj.to_mongo_doc()
        if cur_doc == snap:
            return
        if obj.__immutable__:
            raise ValueError(f"{obj.__collection__} is append-only and cannot be modified")
        for fname, fref in obj.__fields__.items():
            if fref.onupdate is not None and cur_doc.get(fname) == snap.get(fname):
                new_ts = fref.onupdate()
                obj._values[fname] = new_ts
                cur_doc[fname] = _storage_value(new_ts, fref.ftype)

        self._check_unique(obj, cur_doc, is_insert=False)
        coll = self._db[obj.__collection__]
        diff = {k: v for k, v in cur_doc.items() if k != "_id" and v != snap.get(k)}
        removed = {k: "" for k in snap if k != "_id" and k not in cur_doc}
        if not diff and not removed:
            return

        doc_id = cur_doc.get("_id")
        if obj.__version_col__:
            vcol = obj.__version_col__
            old_ver = int(snap.get(vcol) or 1)
            new_ver = old_ver + 1
            diff[vcol] = new_ver
            update_op: dict[str, Any] = {"$set": diff}
            if removed:
                update_op["$unset"] = removed
            res = coll.update_one({"_id": doc_id, vcol: old_ver}, update_op)
            if res.matched_count != 1:
                raise StaleDocumentError(f"Optimistic lock conflict on {obj.__collection__} ({doc_id})")
            obj._values[vcol] = new_ver
            cur_doc[vcol] = new_ver
        else:
            update_op = {}
            if diff:
                update_op["$set"] = diff
            if removed:
                update_op["$unset"] = removed
            try:
                coll.update_one({"_id": doc_id}, update_op)
            except DuplicateKeyError as exc:
                raise DuplicateRecordError(f"Duplicate key in {obj.__collection__}: {exc}") from exc

        pk_key = str(cur_doc.get(obj.__pk__) if cur_doc.get(obj.__pk__) is not None else doc_id)
        self._loaded[(obj.__collection__, pk_key)] = (obj, copy.deepcopy(cur_doc))

    def _has_dirty(self) -> bool:
        for obj, snap in self._loaded.values():
            if self._is_obj_dirty(obj, snap):
                return True
        return False

    @staticmethod
    def _is_obj_dirty(obj: MongoDocument, snap: dict[str, Any]) -> bool:
        vals = obj._values
        for fname, fref in obj.__fields__.items():
            cur = vals.get(fname)
            if cur is None and snap.get(fname) is None:
                continue
            if _storage_value(cur, fref.ftype) != snap.get(fname):
                return True
        return False

    def flush(self) -> None:
        if _FLUSH_HOOKS and (self._new or self._has_dirty()):
            for hook in list(_FLUSH_HOOKS):
                try:
                    hook(self)
                except Exception:
                    pass
        pending_new = list(self._new)
        self._new.clear()
        for obj in pending_new:
            self._flush_insert(obj)
            self._has_uncommitted_writes = True

        for key, (obj, snap) in list(self._loaded.items()):
            if self._is_obj_dirty(obj, snap):
                self._flush_update(obj, snap)
                self._has_uncommitted_writes = True

    def commit(self) -> None:
        self.flush()
        self._has_uncommitted_writes = False
        self._deleted_pks.clear()
        for hook in list(_COMMIT_HOOKS):
            try:
                hook(self)
            except Exception:
                pass

    def rollback(self) -> None:
        # Revert in-memory dirty objects back to their last committed snapshot
        self._new.clear()
        self._deleted_pks.clear()
        self._has_uncommitted_writes = False
        for obj, snap in self._loaded.values():
            for fname, fref in obj.__fields__.items():
                if fname in snap:
                    obj._values[fname] = _python_value(snap[fname], fref.ftype)

    def refresh(self, obj: MongoDocument) -> None:
        pk_val = obj.pk_value()
        if pk_val is None:
            return
        coll = self._db[obj.__collection__]
        pk_lookup = pk_val if isinstance(pk_val, int) else str(pk_val)
        doc = coll.find_one({"$or": [{obj.__pk__: pk_val}, {"_id": pk_lookup}]})
        if doc is None:
            return
        for fname, fref in obj.__fields__.items():
            if fname in doc:
                obj._values[fname] = _python_value(doc[fname], fref.ftype)
            else:
                obj._values[fname] = fref.make_default()
        obj._extra = {k: v for k, v in doc.items() if k != "_id" and k not in obj.__fields__}
        pk_key = str(obj.pk_value())
        self._loaded[(obj.__collection__, pk_key)] = (obj, copy.deepcopy(obj.to_mongo_doc()))

    def close(self) -> None:
        self._new.clear()
        self._loaded.clear()
        self._deleted_pks.clear()
        self._has_uncommitted_writes = False

    def __enter__(self) -> "MongoSession":
        return self

    def __exit__(self, exc_type: Any, exc: Any, tb: Any) -> None:
        if exc_type is not None:
            self.rollback()
        self.close()


# Alias for type hints across the codebase
Session = MongoSession
