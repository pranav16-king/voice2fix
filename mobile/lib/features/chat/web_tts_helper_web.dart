import 'dart:async';
import 'dart:js_interop';
import 'dart:js_interop_unsafe';

import 'package:web/web.dart' as web;

import 'web_tts_helper.dart';

int _speakSeq = 0;
JSObject? _activeUtterance;
Completer<WebTtsResult>? _activeCompleter;
DateTime? _lastCancelAt;

bool isWebTtsSupported() {
  try {
    return globalContext['speechSynthesis'] != null &&
        globalContext['SpeechSynthesisUtterance'] != null;
  } catch (_) {
    return false;
  }
}

void _detachActive() {
  final u = _activeUtterance;
  _activeUtterance = null;
  if (u != null) {
    try {
      u['onend'] = null;
      u['onerror'] = null;
    } catch (_) {}
  }
}

void _completeActive(WebTtsResult result) {
  final c = _activeCompleter;
  _activeCompleter = null;
  if (c != null && !c.isCompleted) {
    c.complete(result);
  }
}

Future<List<Map<String, String>>> getWebTtsVoices() async {
  if (!isWebTtsSupported()) return const <Map<String, String>>[];
  try {
    final synth = web.window.speechSynthesis;
    var voices = synth.getVoices().toDart;
    if (voices.isEmpty) {
      // Chrome populates SpeechSynthesis voices asynchronously on first query.
      await Future<void>.delayed(const Duration(milliseconds: 120));
      voices = synth.getVoices().toDart;
    }
    return voices
        .where((v) => v.name.trim().isNotEmpty && v.lang.trim().isNotEmpty)
        .map(
          (v) => <String, String>{
            'name': v.name,
            'locale': v.lang,
            'network_required': v.localService ? 'false' : 'true',
          },
        )
        .toList(growable: false);
  } catch (_) {
    return const <Map<String, String>>[];
  }
}

Future<WebTtsResult> speakWebTts({
  required String text,
  required String localeTag,
  String? voiceName,
  double rate = 0.96,
  double pitch = 1.05,
  double volume = 1.0,
}) async {
  if (!isWebTtsSupported()) {
    return const WebTtsResult(ok: false, errorCode: 'unsupported');
  }
  final clean = text.trim();
  if (clean.isEmpty) return const WebTtsResult(ok: true);

  final mySeq = ++_speakSeq;
  try {
    final synth = web.window.speechSynthesis;
    final wasActive = _activeUtterance != null || synth.speaking || synth.pending;

    // Detach callbacks before cancel so Chrome never emits stale canceled/interrupted events.
    _detachActive();
    _completeActive(const WebTtsResult(ok: true, canceled: true));
    if (wasActive) {
      _lastCancelAt = DateTime.now();
      try {
        synth.cancel();
      } catch (_) {}
    }

    if (_lastCancelAt != null) {
      final elapsedMs = DateTime.now().difference(_lastCancelAt!).inMilliseconds;
      if (elapsedMs < 110) {
        await Future<void>.delayed(Duration(milliseconds: 110 - elapsedMs));
      }
    }
    if (mySeq != _speakSeq) {
      return const WebTtsResult(ok: true, canceled: true);
    }

    try {
      synth.resume();
    } catch (_) {}

    final utter = web.SpeechSynthesisUtterance(clean);
    utter.lang = localeTag;
    utter.rate = rate.clamp(0.5, 2.0);
    utter.pitch = pitch.clamp(0.5, 2.0);
    utter.volume = volume.clamp(0.0, 1.0);

    if (voiceName != null && voiceName.trim().isNotEmpty) {
      try {
        final target = voiceName.trim();
        for (final v in synth.getVoices().toDart) {
          if (v.name == target) {
            utter.voice = v;
            break;
          }
        }
      } catch (_) {}
    }

    final completer = Completer<WebTtsResult>();
    final utterObj = utter as JSObject;
    _activeUtterance = utterObj;
    _activeCompleter = completer;

    utterObj['onend'] = (() {
      if (mySeq != _speakSeq) return;
      _detachActive();
      _completeActive(const WebTtsResult(ok: true));
    }).toJS;

    utterObj['onerror'] = ((JSAny? evAny) {
      if (mySeq != _speakSeq) return;
      var code = 'synthesis-failed';
      if (evAny != null && evAny.isA<JSObject>()) {
        final errVal = (evAny as JSObject)['error'];
        if (errVal != null && errVal.isA<JSString>()) {
          code = (errVal as JSString).toDart.trim().toLowerCase();
        }
      }
      _detachActive();
      if (code == 'canceled' || code == 'interrupted') {
        _completeActive(const WebTtsResult(ok: true, canceled: true));
      } else {
        _completeActive(WebTtsResult(ok: false, errorCode: code));
      }
    }).toJS;

    synth.speak(utter);

    final waitMs = (clean.length * 95).clamp(3200, 32000);
    return await completer.future.timeout(
      Duration(milliseconds: waitMs),
      onTimeout: () {
        if (mySeq == _speakSeq) {
          _detachActive();
        }
        return const WebTtsResult(ok: true);
      },
    );
  } catch (_) {
    if (mySeq == _speakSeq) {
      _detachActive();
    }
    return const WebTtsResult(ok: false, errorCode: 'synthesis-failed');
  }
}

Future<void> stopWebTts() async {
  _speakSeq++;
  _detachActive();
  _completeActive(const WebTtsResult(ok: true, canceled: true));
  if (!isWebTtsSupported()) return;
  _lastCancelAt = DateTime.now();
  try {
    web.window.speechSynthesis.cancel();
  } catch (_) {}
}
