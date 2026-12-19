// Microphone / speech-recognition error messages (Telugu + English). Pure data so it can be unit-tested.
export const E = (te, en, retryable = true) => ({ te, en, retryable })
export const ERR = {
  'not-allowed': E('మైక్రోఫోన్ అనుమతి లేదు. బ్రౌజర్ అడ్రస్ బార్‌లోని 🔒 గుర్తు నొక్కి మైక్రోఫోన్ అనుమతించండి, లేదా టైప్ చేయండి.', 'Microphone is blocked. Click the 🔒 icon in the address bar, allow the microphone, then try again — or type your answer.'),
  'service-not-allowed': E('ఈ బ్రౌజర్ వాయిస్ సేవను అనుమతించడం లేదు. టైప్ చేయండి.', 'The browser does not allow its speech service. Please type.', false),
  'no-speech': E('ఏమీ వినిపించలేదు. మళ్లీ ప్రయత్నించండి లేదా టైప్ చేయండి.', 'I did not hear anything. Try again, or type your answer.'),
  'audio-capture': E('మైక్రోఫోన్ దొరకలేదు. మైక్ కనెక్ట్ చేసి మళ్లీ ప్రయత్నించండి లేదా టైప్ చేయండి.', 'No microphone found. Connect one and retry, or type.'),
  network: E('వాయిస్ గుర్తింపుకు ఇంటర్నెట్ అవసరం. కనెక్షన్ చూసి మళ్లీ ప్రయత్నించండి లేదా టైప్ చేయండి.', 'Speech recognition needs an internet connection. Check it and retry, or type.'),
  'language-not-supported': E('ఈ పరికరంలో తెలుగు వాయిస్ ఇన్‌పుట్ లేదు. టైప్ చేయండి.', 'Telugu voice input is not supported here. Please type.', false),
  aborted: null,
}


// Chrome only exposes the microphone / speech recognition on HTTPS or localhost ("secure context").
export const INSECURE = E('ఈ పేజీ సురక్షిత (HTTPS) చిరునామాలో లేదు, అందుకే మైక్రోఫోన్ పనిచేయదు. HTTPS లింక్ లేదా USB (adb reverse) ద్వారా తెరవండి, లేదా టైప్ చేయండి.', 'The microphone only works on HTTPS or localhost, and this page is plain http on the network. Open it through an HTTPS link or a USB (adb reverse) tunnel, or type your answers.', false)
