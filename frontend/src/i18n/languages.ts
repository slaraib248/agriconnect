export interface ScheduledLanguage {
  code: string;
  name: string;
  nativeName: string;
  speechLocale: string;
  active: boolean;
}

export const SCHEDULED_LANGUAGES: ScheduledLanguage[] = [
  { code: 'en', name: 'English', nativeName: 'English', speechLocale: 'en-IN', active: true },
  { code: 'kn', name: 'Kannada', nativeName: 'ಕನ್ನಡ', speechLocale: 'kn-IN', active: true },
  { code: 'hi', name: 'Hindi', nativeName: 'हिन्दी', speechLocale: 'hi-IN', active: true },
  { code: 'as', name: 'Assamese', nativeName: 'অসমীয়া', speechLocale: 'as-IN', active: false },
  { code: 'bn', name: 'Bengali', nativeName: 'বাংলা', speechLocale: 'bn-IN', active: false },
  { code: 'brx', name: 'Bodo', nativeName: 'बड़ो', speechLocale: 'brx-IN', active: false },
  { code: 'doi', name: 'Dogri', nativeName: 'डोगरी', speechLocale: 'doi-IN', active: false },
  { code: 'gu', name: 'Gujarati', nativeName: 'ગુજરાતી', speechLocale: 'gu-IN', active: false },
  { code: 'ks', name: 'Kashmiri', nativeName: 'कॉशुर', speechLocale: 'ks-IN', active: false },
  { code: 'kok', name: 'Konkani', nativeName: 'कोंकणी', speechLocale: 'kok-IN', active: false },
  { code: 'mai', name: 'Maithili', nativeName: 'मैथिली', speechLocale: 'mai-IN', active: false },
  { code: 'ml', name: 'Malayalam', nativeName: 'മലയാളം', speechLocale: 'ml-IN', active: false },
  { code: 'mni', name: 'Manipuri', nativeName: 'মৈতৈলোন্', speechLocale: 'mni-IN', active: false },
  { code: 'mr', name: 'Marathi', nativeName: 'मराठी', speechLocale: 'mr-IN', active: false },
  { code: 'ne', name: 'Nepali', nativeName: 'नेपाली', speechLocale: 'ne-IN', active: false },
  { code: 'or', name: 'Odia', nativeName: 'ଓଡ଼ିଆ', speechLocale: 'or-IN', active: false },
  { code: 'pa', name: 'Punjabi', nativeName: 'ਪੰਜਾਬੀ', speechLocale: 'pa-IN', active: false },
  { code: 'sa', name: 'Sanskrit', nativeName: 'संस्कृतम्', speechLocale: 'sa-IN', active: false },
  { code: 'sat', name: 'Santali', nativeName: 'ᱥᱟᱱᱛᱟᱲᱤ', speechLocale: 'sat-IN', active: false },
  { code: 'sd', name: 'Sindhi', nativeName: 'سنڌي', speechLocale: 'sd-IN', active: false },
  { code: 'ta', name: 'Tamil', nativeName: 'தமிழ்', speechLocale: 'ta-IN', active: false },
  { code: 'te', name: 'Telugu', nativeName: 'తెలుగు', speechLocale: 'te-IN', active: false },
  { code: 'ur', name: 'Urdu', nativeName: 'اردو', speechLocale: 'ur-IN', active: false },
];

export const ACTIVE_LANGUAGES = SCHEDULED_LANGUAGES.filter((l) => l.active);
