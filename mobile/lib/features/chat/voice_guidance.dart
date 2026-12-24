import 'chat_models.dart';

final _hazard = RegExp(
  r'\b(live|exposed|sparking)\s+(?:electric(?:al)?\s+)?wires?\b|\bgas\s+leak(?:s|ing|age)?\b|\b(?:injur(?:ed|y|ies)|bleeding|electrocuted)\b|'
  r'(?:गॅस|गैस)\s*(?:गळ|लीक|रिस|लिक)|(?:वीज|विजे|बिजली|करंट|लाईव्ह|लाइव).{0,18}तार|(?:जखम|घायल|चोट|दुखापत|रक्तस्राव)',
  caseSensitive: false,
);

String emergencyGuidance(String text, String language) {
  if (!_hazard.hasMatch(text)) return '';
  return switch (language) {
    'hi' => 'अगर अभी खतरा है, तो शिकायत दर्ज करने से पहले 112 पर कॉल करें।',
    'mr' => 'आत्ता धोका असल्यास, तक्रार नोंदवण्यापूर्वी 112 वर कॉल करा.',
    _ =>
      'If anyone is in immediate danger, call 112 before filing a complaint.',
  };
}

bool disputedNumber(String text, List<String> alternatives) {
  final digits = RegExp(r'[0-9०-९]+');
  final matches = digits.allMatches(text);
  if (matches.length != 1 || matches.single[0]!.length > 6) return false;
  return alternatives.any((other) => other != text &&
      other.replaceAll(digits, '#') == text.replaceAll(digits, '#'));
}

String clarifySpeech(String language, String text, List<String> alternatives) {
  if (disputedNumber(text, alternatives)) {
    return switch (language) {
      'hi' => 'कृपया सिर्फ़ नंबर दोहराएं।',
      'mr' => 'कृपया फक्त क्रमांक पुन्हा सांगा.',
      _ => 'Please repeat just the number.',
    };
  }
  return switch (language) {
    'hi' => 'कृपया सिर्फ़ अस्पष्ट हिस्सा फिर से बताएं।',
    'mr' => 'कृपया फक्त अस्पष्ट भाग पुन्हा सांगा.',
    _ => 'Please repeat just the unclear part.',
  };
}

/// Read draft fields without converting numerals, units or place names.
/// Never echo long strings of digits (phone numbers or account identifiers).
String draftReadback(GrievanceDraft draft, String language, String reply) {
  final values = <String>{
    draft.broadLocationLocality.trim(),
    draft.broadLocationTaluka.trim(),
    ...RegExp(r'[0-9०-९]+(?:[./-][0-9०-९]+)*')
        .allMatches(draft.description)
        .map((m) => m[0]!)
        .where((n) => n.length <= 6)
        .take(4),
  }..removeWhere(
      (s) => s.isEmpty || reply.toLowerCase().contains(s.toLowerCase()));
  if (values.isEmpty) return '';
  final facts = values.join(', ');
  return switch (language) {
    'hi' => 'कृपया जाँच लें, $facts।',
    'mr' => 'कृपया तपासून घ्या, $facts.',
    _ => 'Please check these details, $facts.',
  };
}
