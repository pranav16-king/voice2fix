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
  _lastPartial = '';
  _userStopped = false;

  try {
    final rec = ctor.callAsConstructor<JSObject>();
    final localeTag = _toLocaleTag(languageCode);
    if (localeTag.isNotEmpty) {
      rec['lang'] = localeTag.toJS;
    }
    rec['interimResults'] = true.toJS;
    rec['continuous'] = false.toJS;
    rec['maxAlternatives'] = 1.toJS;

    rec['onresult'] = ((JSAny? eventAny) {
      if (eventAny == null || _activeRec == null) return;
      final ev = eventAny as JSObject;
      final results = ev['results'] as JSObject?;
      if (results == null) return;
      final lenAny = results['length'];
      final len = (lenAny != null && lenAny.isA<JSNumber>())
          ? (lenAny as JSNumber).toDartInt
          : 0;
      final sb = StringBuffer();
      var hasFinal = false;
      for (var i = 0; i < len; i++) {
        final item = results.callMethod<JSObject?>('item'.toJS, i.toJS);
        if (item == null) continue;
        final isFinalAny = item['isFinal'];
        if (isFinalAny != null &&
            isFinalAny.isA<JSBoolean>() &&
            (isFinalAny as JSBoolean).toDart) {
          hasFinal = true;
        }
        final alt = item.callMethod<JSObject?>('item'.toJS, 0.toJS);
        final txAny = alt?['transcript'];
        final tx = (txAny != null && txAny.isA<JSString>())
            ? (txAny as JSString).toDart.trim()
            : '';
        if (tx.isNotEmpty) {
          if (sb.isNotEmpty) sb.write(' ');
          sb.write(tx);
        }
      }
      final combined = sb.toString().trim();
      if (combined.isEmpty) return;
      _lastPartial = combined;
      if (hasFinal) {
        _lastPartial = '';
        _activeRec = null;
        try {
          rec.callMethod<JSAny?>('stop'.toJS);
        } catch (_) {}
        _webController.add(
          LiveSpeechEvent(type: 'final', text: combined),
        );
      } else {
        _webController.add(
          LiveSpeechEvent(type: 'partial', text: combined),
        );
      }
    }).toJS;

    rec['onspeechstart'] = (() {
      _webController.add(
        const LiveSpeechEvent(type: 'rms', rmsLevel: 0.72),
      );
    }).toJS;

    rec['onerror'] = ((JSAny? errAny) {
      if (_userStopped || _activeRec != rec) return;
      final partial = _lastPartial;
      _lastPartial = '';
      _activeRec = null;
      var codeStr = 'error';
      if (errAny != null && errAny.isA<JSObject>()) {
        final eVal = (errAny as JSObject)['error'];
        if (eVal != null && eVal.isA<JSString>()) {
          codeStr = (eVal as JSString).toDart;
        }
      }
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
      if (_activeRec != rec) return;
      final captured = _lastPartial;
      _lastPartial = '';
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
    _activeRec = null;
    return false;
  }
}

Future<String> stopWebSpeechListening() async {
  _userStopped = true;
  final rec = _activeRec;
  final captured = _lastPartial;
  _activeRec = null;
  if (rec != null) {
    try {
      rec.callMethod<JSAny?>('stop'.toJS);
    } catch (_) {}
  }
  return captured;
}

Future<void> cancelWebSpeechListening() async {
  _userStopped = true;
  final rec = _activeRec;
  _activeRec = null;
  _lastPartial = '';
  if (rec != null) {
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
