import 'dart:async';
import 'dart:js_interop';
import 'dart:js_interop_unsafe';

import 'package:web/web.dart' as web;

import 'live_speech_channel.dart';

final StreamController<LiveSpeechEvent> _webController =
    StreamController<LiveSpeechEvent>.broadcast();

JSObject? _activeRec;
String _lastPartial = '';
bool _userStopped = false;
int _sessionSeq = 0;
int _firstOpenIndex = 0;
final Set<int> _emittedFinalIndices = <int>{};

void _resetSessionState() {
  _lastPartial = '';
  _firstOpenIndex = 0;
  _emittedFinalIndices.clear();
}

void _detachHandlers(JSObject rec) {
  try {
    rec['onresult'] = null;
    rec['onspeechstart'] = null;
    rec['onerror'] = null;
    rec['onend'] = null;
  } catch (_) {}
}

List<String> _extractAlternatives(JSObject item, int maxCount) {
  final altLenAny = item['length'];
  final altLen = (altLenAny != null && altLenAny.isA<JSNumber>())
      ? (altLenAny as JSNumber).toDartInt
      : 1;
  final limit = altLen < maxCount ? altLen : maxCount;
  final out = <String>[];
  for (var j = 0; j < limit; j++) {
    final alt = item.callMethod<JSObject?>('item'.toJS, j.toJS);
    final txAny = alt?['transcript'];
    final tx = (txAny != null && txAny.isA<JSString>())
        ? (txAny as JSString).toDart.trim()
        : '';
    if (tx.isNotEmpty && !out.contains(tx)) {
      out.add(tx);
    }
  }
  return out;
}

JSFunction? _recognitionCtor() {
  final global = globalContext;
  final std = global['SpeechRecognition'];
  if (std != null && std.isA<JSFunction>()) return std as JSFunction;
  final wk = global['webkitSpeechRecognition'];
  if (wk != null && wk.isA<JSFunction>()) return wk as JSFunction;
  return null;
}

bool isWebSpeechSupported() => _recognitionCtor() != null;

Stream<LiveSpeechEvent> webSpeechEvents() => _webController.stream;

String _toLocaleTag(String languageCode) {
  return switch (languageCode.trim().toLowerCase()) {
    'mr' || 'mr-in' => 'mr-IN',
    'hi' || 'hi-in' => 'hi-IN',
    'en' || 'en-in' => 'en-IN',
    _ => '',
  };
}

Future<bool> startWebSpeechListening({required String languageCode}) async {
  final ctor = _recognitionCtor();
  if (ctor == null) return false;

  await cancelWebSpeechListening();
  final sessionSeq = ++_sessionSeq;
  _resetSessionState();
  _userStopped = false;

  try {
    final rec = ctor.callAsConstructor<JSObject>();
    final localeTag = _toLocaleTag(languageCode);
    if (localeTag.isNotEmpty) {
      rec['lang'] = localeTag.toJS;
    }
    rec['interimResults'] = true.toJS;
    rec['continuous'] = true.toJS;
    rec['maxAlternatives'] = 3.toJS;

    rec['onresult'] = ((JSAny? eventAny) {
      if (eventAny == null ||
          _userStopped ||
          sessionSeq != _sessionSeq ||
          _activeRec != rec) {
        return;
      }
      final ev = eventAny as JSObject;
      final results = ev['results'] as JSObject?;
      if (results == null) return;
      final lenAny = results['length'];
      final len = (lenAny != null && lenAny.isA<JSNumber>())
          ? (lenAny as JSNumber).toDartInt
          : 0;
      final resultIdxAny = ev['resultIndex'];
      final resultIdx = (resultIdxAny != null && resultIdxAny.isA<JSNumber>())
          ? (resultIdxAny as JSNumber).toDartInt
          : 0;
      final finalStart =
          resultIdx > _firstOpenIndex ? resultIdx : _firstOpenIndex;

      final newlyFinalParts = <String>[];
      final finalAlternatives = <String>[];
      for (var i = finalStart; i < len; i++) {
        final item = results.callMethod<JSObject?>('item'.toJS, i.toJS);
        if (item == null) continue;
        final isFinalAny = item['isFinal'];
        final isFinal = isFinalAny != null &&
            isFinalAny.isA<JSBoolean>() &&
            (isFinalAny as JSBoolean).toDart;
        if (isFinal && _emittedFinalIndices.add(i)) {
          final alts = _extractAlternatives(item, 3);
          if (alts.isNotEmpty) {
            newlyFinalParts.add(alts.first);
            for (final alt in alts) {
              if (!finalAlternatives.contains(alt)) {
                finalAlternatives.add(alt);
              }
            }
          }
        }
      }

      while (_emittedFinalIndices.contains(_firstOpenIndex)) {
        _firstOpenIndex += 1;
      }

      final interimParts = <String>[];
      for (var i = _firstOpenIndex; i < len; i++) {
        if (_emittedFinalIndices.contains(i)) continue;
        final item = results.callMethod<JSObject?>('item'.toJS, i.toJS);
        if (item == null) continue;
        final alts = _extractAlternatives(item, 1);
        if (alts.isNotEmpty) {
          interimParts.add(alts.first);
        }
      }

      if (newlyFinalParts.isNotEmpty) {
        final finalText = newlyFinalParts.join(' ').trim();
        if (finalText.isNotEmpty) {
          _lastPartial = '';
          _webController.add(
            LiveSpeechEvent(
              type: 'final',
              text: finalText,
              alternatives: finalAlternatives.take(3).toList(),
            ),
          );
        }
      }

      final interimText = interimParts.join(' ').trim();
      if (interimText.isNotEmpty) {
        _lastPartial = interimText;
        _webController.add(
          LiveSpeechEvent(type: 'partial', text: interimText),
        );
      }
    }).toJS;

    rec['onspeechstart'] = (() {
      if (_userStopped || sessionSeq != _sessionSeq || _activeRec != rec) {
        return;
      }
      _webController.add(
        const LiveSpeechEvent(type: 'rms', rmsLevel: 0.72),
      );
    }).toJS;

    rec['onerror'] = ((JSAny? errAny) {
      if (_userStopped || sessionSeq != _sessionSeq || _activeRec != rec) {
        return;
      }
      var codeStr = 'error';
      if (errAny != null && errAny.isA<JSObject>()) {
        final eVal = (errAny as JSObject)['error'];
        if (eVal != null && eVal.isA<JSString>()) {
          codeStr = (eVal as JSString).toDart;
        }
      }
      // Routine abort notifications happen during normal handoffs/stops.
      if (codeStr == 'aborted') {
        return;
      }
      final partial = _lastPartial;
      _resetSessionState();
      _detachHandlers(rec);
      _activeRec = null;
      _webController.add(
        LiveSpeechEvent(
          type: 'error',
          errorMessage: codeStr,
          partialText: partial,
          errorCode: codeStr == 'not-allowed' || codeStr == 'service-not-allowed'
              ? 9
              : 7,
        ),
      );
    }).toJS;

    rec['onend'] = (() {
      if (sessionSeq != _sessionSeq || _activeRec != rec) return;
      final captured = _lastPartial;
      _resetSessionState();
      _detachHandlers(rec);
      _activeRec = null;
      if (_userStopped) return;
      if (captured.isNotEmpty) {
        _webController.add(LiveSpeechEvent(type: 'final', text: captured));
      } else {
        // Notify listener so continuous voice mode re-arms immediately instead
        // of leaving isListening=true on a dead Chrome SpeechRecognition handle.
        _webController.add(const LiveSpeechEvent(type: 'ended'));
      }
    }).toJS;

    _activeRec = rec;
    rec.callMethod<JSAny?>('start'.toJS);
    return true;
  } catch (_) {
    _resetSessionState();
    _activeRec = null;
    return false;
  }
}

Future<String> stopWebSpeechListening() async {
  _userStopped = true;
  _sessionSeq += 1;
  final rec = _activeRec;
  final captured = _lastPartial;
  _activeRec = null;
  _resetSessionState();
  if (rec != null) {
    _detachHandlers(rec);
    try {
      rec.callMethod<JSAny?>('stop'.toJS);
    } catch (_) {}
  }
  return captured;
}

Future<void> cancelWebSpeechListening() async {
  _userStopped = true;
  _sessionSeq += 1;
  final rec = _activeRec;
  _activeRec = null;
  _resetSessionState();
  if (rec != null) {
    _detachHandlers(rec);
    try {
      rec.callMethod<JSAny?>('abort'.toJS);
    } catch (_) {}
  }
}

void unlockWebAudioGesture() {
  try {
    final synth = web.window.speechSynthesis;
    synth.resume();
  } catch (_) {}
}
