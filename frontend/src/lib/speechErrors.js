// Microphone / speech-recognition error messages (Telugu + Hindi + English). Pure data so it can be unit-tested.
export const E = (te, hi, en, retryable = true) => ({ te, hi, en, retryable })
export const ERR = {
  'not-allowed': E(
    'మైక్రోఫోన్ అనుమతి లేదు. బ్రౌజర్ అడ్రస్ బార్‌లోని 🔒 గుర్తు నొక్కి మైక్రోఫోన్ అనుమతించండి, లేదా టైప్ చేయండి.',
    'माइक्रोफ़ोन की अनुमति नहीं है। एड्रेस बार में 🔒 दबाकर अनुमति दें, या टाइप करें।',
    'Microphone is blocked. Click the 🔒 icon in the address bar, allow the microphone, then try again — or type your answer.',
  ),
  'service-not-allowed': E(
    'ఈ బ్రౌజర్ వాయిస్ సేవను అనుమతించడం లేదు. టైప్ చేయండి.',
    'यह ब्राउज़र वॉइस सेवा की अनुमति नहीं देता। कृपया टाइप करें।',
    'The browser does not allow its speech service. Please type.',
    false,
  ),
  'no-speech': E(
    'ఏమీ వినిపించలేదు. మైక్ వాల్యూమ్ చూసి గట్టిగా మాట్లాడండి లేదా టైప్ చేయండి.',
    'कुछ सुनाई नहीं दिया। माइक की आवाज़ जाँचकर दोबारा बोलें या टाइप करें।',
    'I did not hear anything. Check your microphone input, speak clearly, or type your answer.',
  ),
  'audio-capture': E(
    'మైక్రోఫోన్ దొరకలేదు. మైక్ కనెక్ట్ చేసి మళ్లీ ప్రయత్నించండి లేదా టైప్ చేయండి.',
    'माइक्रोफ़ोन नहीं मिला। माइक जोड़कर दोबारा कोशिश करें या टाइप करें।',
    'No microphone found. Connect one and retry, or type.',
  ),
  network: E(
    'వాయిస్ గుర్తింపుకు ఇంటర్నెట్ అవసరం. కనెక్షన్ చూసి మళ్లీ ప్రయత్నించండి లేదా టైప్ చేయండి.',
    'आवाज़ पहचानने के लिए इंटरनेट ज़रूरी है। कनेक्शन जाँचें या टाइप करें।',
    'Speech recognition needs an internet connection. Check it and retry, or type.',
  ),
  'language-not-supported': E(
    'ఈ పరికరంలో ఈ భాష వాయిస్ ఇన్‌పుట్ లేదు. టైప్ చేయండి.',
    'इस डिवाइस पर इस भाषा का वॉइस इनपुट उपलब्ध नहीं है। कृपया टाइप करें।',
    'Voice input for this language is not supported here. Please type.',
    false,
  ),
  aborted: null,
}

// Chrome only exposes the microphone / speech recognition on HTTPS or localhost ("secure context").
export const INSECURE = E(
  'ఈ పేజీ సురక్షిత (HTTPS) చిరునామాలో లేదు, అందుకే మైక్రోఫోన్ పనిచేయదు. HTTPS లింక్ లేదా USB (adb reverse) ద్వారా తెరవండి, లేదా టైప్ చేయండి.',
  'यह पेज सुरक्षित (HTTPS) पते पर नहीं है, इसलिए माइक्रोफ़ोन काम नहीं करेगा। HTTPS लिंक या USB (adb reverse) से खोलें, या टाइप करें।',
  'The microphone only works on HTTPS or localhost, and this page is plain http on the network. Open it through an HTTPS link or a USB (adb reverse) tunnel, or type your answers.',
  false,
)
