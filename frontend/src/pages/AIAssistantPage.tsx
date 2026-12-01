import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  AlertTriangle,
  Bot,
  CheckCircle2,
  Edit3,
  Gauge,
  Globe2,
  Mic,
  MicOff,
  Play,
  RotateCcw,
  Send,
  ShieldCheck,
  Sparkles,
  Volume2,
  XCircle,
} from 'lucide-react';
import { useNavigate } from 'react-router-dom';

import { RoleBanner } from '../components/common/RoleBanner';
import { SimulationBadge } from '../components/common/SimulationBadge';
import { useAuth } from '../context/AuthContext';
import api from '../services/api';

interface LanguageItem {
  code: string;
  name: string;
  native_name: string;
  speech_locale: string;
  stt_provider: string;
  tts_provider: string;
  tier: 'production' | 'beta' | 'text_only';
  last_tested_at?: string | null;
}

interface ChatTurn {
  role: 'user' | 'assistant';
  text: string;
  spokenText?: string;
  audioUrl?: string | null;
  audioProvider?: string;
  fallbackNotice?: string | null;
  isDemoVoice?: boolean;
  meta?: string;
}

interface NavIntent {
  id: string;
  route: string;
  label: string;
  phrases: string; // comma-separated multilingual keywords
}

const DEFAULT_NAV_INTENTS: NavIntent[] = [
  { id: 'bids', route: '/app/bids', label: 'Live Bids', phrases: 'open live bids, live bids, ಬಿಡ್ ತೆರೆಯಿರಿ, बोली खोलें' },
  { id: 'shipments', route: '/app/logistics', label: 'Track Shipment', phrases: 'track my shipment, shipment, ಸಾಗಣೆ ಟ್ರ್ಯಾಕ್, शिपमेंट ट्रैक' },
  { id: 'prices', route: '/app/market-intel', label: 'Market Prices', phrases: 'open market prices, mandi prices, ಮಾರುಕಟ್ಟೆ ಬೆಲೆ, मंडी भाव' },
  { id: 'rewards', route: '/app/rewards', label: 'Rewards', phrases: 'open rewards, my points, ಬಹುಮಾನ, रिवॉर्ड' },
  { id: 'back', route: '__BACK__', label: 'Go Back', phrases: 'go back, previous page, ಹಿಂದಕ್ಕೆ ಹೋಗಿ, वापस जाएं' },
  { id: 'help', route: '__HELP__', label: 'Voice Help', phrases: 'help, ಸಹಾಯ, मदद' },
];

const NAV_INTENTS_STORAGE_KEY = 'agriconnect_voice_nav_intents_v1';

const QUICK_CHIPS_BY_LANG: Record<string, string[]> = {
  en: [
    'What is tomato price in Shivamogga?',
    'Show my active bids and rewards',
    'Open live bids',
    'Track my shipment',
  ],
  kn: [
    'ಶಿವಮೊಗ್ಗದಲ್ಲಿ ಟೊಮೆಟೊ ಬೆಲೆ ಎಷ್ಟು?',
    'ನನ್ನ ಸಕ್ರಿಯ ಬಿಡ್ ಮತ್ತು ಬಹುಮಾನ ತೋರಿಸಿ',
    'ಬಿಡ್ ತೆರೆಯಿರಿ',
    'ಸಾಗಣೆ ಟ್ರ್ಯಾಕ್',
  ],
  hi: [
    'शिवमोग्गा में टमाटर का भाव क्या है?',
    'मेरी बोलियां और रिवॉर्ड दिखाएं',
    'बोली खोलें',
    'शिपमेंट ट्रैक',
  ],
  ta: ['சிவமொக்காவில் தக்காளி விலை என்ன?', 'என் ஏலம் மற்றும் வெகுமதி காட்டு', 'open live bids'],
  te: ['శివమొగ్గలో టమోటా ధర ఎంత?', 'నా బిడ్లు మరియు రివార్డులు చూపించు', 'open live bids'],
};

const TEXT_ONLY_NOTICES: Record<string, string> = {
  en: 'Audio is not yet available for this language (text-only mode).',
  kn: 'ಈ ಭಾಷೆಗೆ ಆಡಿಯೋ ಲಭ್ಯವಿಲ್ಲ (ಪಠ್ಯ ಮಾತ್ರ).',
  hi: 'इस भाषा के लिए ऑडियो उपलब्ध नहीं है (केवल टेक्स्ट)।',
};

const SAMPLE_GREETING: Record<string, string> = {
  en: 'Namaskara! Tap the mic and ask about tomato prices, live bids, or shipments.',
  kn: 'ನಮಸ್ಕಾರ! ಟೊಮೆಟೊ ಬೆಲೆ ಅಥವಾ ನೇರ ಬಿಡ್‌ಗಳ ಬಗ್ಗೆ ಕೇಳಿ.',
  hi: 'नमस्कार! टमाटर का भाव या लाइव बोली के बारे में पूछें।',
};

const NO_BROWSER_VOICE_NOTICE: Record<string, string> = {
  en: 'Your browser has no installed voice for this language. Playing a short placeholder tone only (not real speech).',
  kn: 'ಈ ಭಾಷೆಗೆ ಬ್ರೌಸರ್‌ನಲ್ಲಿ ಧ್ವನಿ ಲಭ್ಯವಿಲ್ಲ. ಕೇವಲ ಪ್ಲೇಸ್‌ಹೋಲ್ಡರ್ ಶಬ್ದವನ್ನು ಮಾತ್ರ ಪ್ಲೇ ಮಾಡಲಾಗುತ್ತಿದೆ (ನಿಜವಾದ ಮಾತಲ್ಲ).',
  hi: 'आपके ब्राउज़र में इस भाषा के लिए आवाज़ उपलब्ध नहीं है। केवल प्लेसहोल्डर ध्वनि बजाई जा रही है (असली भाषण नहीं)।',
  ta: 'இந்த மொழிக்கு உலாவியில் குரல் இல்லை. மாதிரி ஒலி மட்டுமே இயக்கப்படுகிறது (உண்மையான பேச்சு அல்ல).',
  te: 'ఈ భాషకు బ్రౌజర్‌లో వాయిస్ అందుబాటులో లేదు. ప్లేస్‌హోల్డర్ శబ్దం మాత్రమే ప్లే అవుతోంది (నిజమైన మాట కాదు).',
};

export const AIAssistantPage: React.FC = () => {
  const { user } = useAuth();
  const navigate = useNavigate();

  const [languages, setLanguages] = useState<LanguageItem[]>([]);
  const [lang, setLang] = useState<string>(user?.preferred_language || 'en');
  const [query, setQuery] = useState('');
  const [listening, setListening] = useState(false);
  const [loading, setLoading] = useState(false);
  const [saveRecording, setSaveRecording] = useState(false);
  const [caption, setCaption] = useState('Tap the microphone or pick a quick chip to hear grounded farm & market answers.');
  const [playbackRate, setPlaybackRate] = useState<1 | 0.75>(1);
  const [lastReply, setLastReply] = useState<ChatTurn | null>(null);
  const [turns, setTurns] = useState<ChatTurn[]>([]);

  // Editable voice navigation intent table
  const [navIntents, setNavIntents] = useState<NavIntent[]>(() => {
    try {
      const saved = localStorage.getItem(NAV_INTENTS_STORAGE_KEY);
      return saved ? JSON.parse(saved) : DEFAULT_NAV_INTENTS;
    } catch {
      return DEFAULT_NAV_INTENTS;
    }
  });
  const [showIntentModal, setShowIntentModal] = useState(false);

  // Money action confirmation gate
  const [pendingMoneyAction, setPendingMoneyAction] = useState<{ summary: string; targetRoute: string } | null>(null);

  const audioRef = useRef<HTMLAudioElement | null>(null);

  useEffect(() => {
    api.get<{ languages: LanguageItem[] }>('/voice/languages').then((res) => {
      setLanguages(res.data.languages || []);
    });
  }, []);

  const currentLangMeta = useMemo(
    () => languages.find((l) => l.code === lang) || { code: lang, name: lang.toUpperCase(), native_name: lang, speech_locale: 'en-IN', stt_provider: 'browser', tts_provider: 'browser', tier: 'beta' as const },
    [languages, lang],
  );

  const speakBrowserText = (text: string, locale: string, rate = 1) => {
    if (!('speechSynthesis' in window)) return;
    window.speechSynthesis.cancel();
    const utter = new SpeechSynthesisUtterance(text);
    utter.lang = locale || 'en-IN';
    utter.rate = rate;
    window.speechSynthesis.speak(utter);
  };

  const playTurnAudio = (turn: ChatTurn, rate: 1 | 0.75 = playbackRate) => {
    setPlaybackRate(rate);
    const spoken = turn.spokenText || turn.text;
    setCaption(spoken);

    // 1. If a real cloud TTS provider (Bhashini / Indic-TTS) generated audio, play it directly
    if (turn.audioUrl && turn.audioProvider && turn.audioProvider !== 'demo_voice' && audioRef.current) {
      audioRef.current.src = turn.audioUrl;
      audioRef.current.playbackRate = rate;
      audioRef.current.play().catch(() => {
        speakBrowserText(spoken, currentLangMeta.speech_locale, rate);
      });
      return;
    }

    // 2. No cloud key: try browser speechSynthesis voice for the selected language FIRST
    if (currentLangMeta.tier !== 'text_only' && 'speechSynthesis' in window) {
      const voices = window.speechSynthesis.getVoices();
      const targetPrefix = (currentLangMeta.speech_locale || lang).toLowerCase().split('-')[0];
      const matchedVoice = voices.find((v) => v.lang.toLowerCase().startsWith(targetPrefix));
      if (matchedVoice) {
        window.speechSynthesis.cancel();
        const utter = new SpeechSynthesisUtterance(spoken);
        utter.voice = matchedVoice;
        utter.lang = matchedVoice.lang;
        utter.rate = rate;
        window.speechSynthesis.speak(utter);
        return;
      }
    }

    // 3. Browser has no voice for this language: show notice in that language and clarify demo tone is a placeholder
    if (currentLangMeta.tier !== 'text_only') {
      const placeholderNotice = NO_BROWSER_VOICE_NOTICE[lang] || NO_BROWSER_VOICE_NOTICE.en;
      setCaption(`${placeholderNotice} — ${spoken}`);
      if (turn.audioUrl && audioRef.current) {
        audioRef.current.src = turn.audioUrl;
        audioRef.current.playbackRate = rate;
        audioRef.current.play().catch(() => {});
      }
    }
  };

  const handleHearSample = (item: LanguageItem) => {
    if (item.tier === 'text_only') {
      setCaption(TEXT_ONLY_NOTICES[item.code] || TEXT_ONLY_NOTICES.en);
      return;
    }
    const sample = SAMPLE_GREETING[item.code] || `Hello! Testing ${item.name} voice support on AgriConnect AI.`;
    setCaption(sample);
    speakBrowserText(sample, item.speech_locale, 1);
  };

  const checkVoiceNavigation = (input: string): NavIntent | null => {
    const low = input.trim().toLowerCase();
    for (const intent of navIntents) {
      const tokens = intent.phrases.split(',').map((p) => p.trim().toLowerCase()).filter(Boolean);
      if (tokens.some((tok) => low.includes(tok))) {
        return intent;
      }
    }
    return null;
  };

  const checkMoneyAction = (input: string): { summary: string; targetRoute: string } | null => {
    const low = input.toLowerCase();
    if (/\b(place bid|confirm bid|pay|payment|list crop|create listing)\b/.test(low) || /ಬಿಡ್ ಹಾಕು|ಪಾವತಿ/.test(low)) {
      const target = low.includes('list') ? '/app/add-crop' : low.includes('pay') ? '/app/wallet' : '/app/bids';
      return {
        summary: `You requested a money action: "${input}". Please confirm aloud ("confirm" / "yes") or tap Confirm below before proceeding.`,
        targetRoute: target,
      };
    }
    return null;
  };

  const executeConfirmedMoneyAction = () => {
    if (!pendingMoneyAction) return;
    const msg = `Confirmed. Opening ${pendingMoneyAction.targetRoute}.`;
    setCaption(msg);
    speakBrowserText(msg, currentLangMeta.speech_locale, 1);
    const dest = pendingMoneyAction.targetRoute;
    setPendingMoneyAction(null);
    navigate(dest);
  };

  const sendQuery = async (textOverride?: string) => {
    const text = (textOverride ?? query).trim();
    if (!text || loading) return;

    // 1. Check spoken confirmation for pending money action
    if (pendingMoneyAction && /^(yes|confirm|ok|proceed|ಹೌದು|हाँ)/i.test(text)) {
      setQuery('');
      executeConfirmedMoneyAction();
      return;
    }

    // 2. Check money action gate (must repeat details aloud & require confirmation)
    const moneyReq = checkMoneyAction(text);
    if (moneyReq) {
      setPendingMoneyAction(moneyReq);
      setCaption(moneyReq.summary);
      speakBrowserText(moneyReq.summary, currentLangMeta.speech_locale, 1);
      setQuery('');
      return;
    }

    // 3. Check voice navigation intent table
    const navMatch = checkVoiceNavigation(text);
    if (navMatch) {
      setQuery('');
      if (navMatch.route === '__HELP__') {
        const helpText = 'You can ask about crop prices, active bids, rewards, or say open live bids, track my shipment, or go back.';
        setCaption(helpText);
        speakBrowserText(helpText, currentLangMeta.speech_locale, 1);
        return;
      }
      const spokenNav = `Understood: ${navMatch.label}. Navigating now.`;
      setCaption(spokenNav);
      speakBrowserText(spokenNav, currentLangMeta.speech_locale, 1);
      setTimeout(() => {
        if (navMatch.route === '__BACK__') navigate(-1);
        else navigate(navMatch.route);
      }, 650);
      return;
    }

    setTurns((prev) => [...prev, { role: 'user', text }]);
    if (!textOverride) setQuery('');
    setLoading(true);
    try {
      const res = await api.post('/voice/ask', {
        text,
        language: lang,
        save_recording: saveRecording,
      });
      const data = res.data;
      const assistantTurn: ChatTurn = {
        role: 'assistant',
        text: data.answer_text,
        spokenText: data.spoken_text,
        audioUrl: data.audio_url,
        audioProvider: data.audio_provider,
        fallbackNotice: data.fallback_notice,
        isDemoVoice: data.is_demo_voice,
        meta: `Lang: ${data.language} (${data.tier}) • Audio: ${data.audio_provider} • Privacy: ${data.recording_saved ? 'opt-in saved' : 'not stored'}`,
      };
      setTurns((prev) => [...prev, assistantTurn]);
      setLastReply(assistantTurn);
      // Auto-play answer
      playTurnAudio(assistantTurn, playbackRate);
    } catch {
      const errText = 'Sorry, I could not fetch the voice response right now. Please try again.';
      setCaption(errText);
      speakBrowserText(errText, currentLangMeta.speech_locale, 1);
      setTurns((prev) => [...prev, { role: 'assistant', text: errText }]);
    } finally {
      setLoading(false);
    }
  };

  const toggleVoiceInput = () => {
    const SpeechRec =
      (window as unknown as { SpeechRecognition?: new () => unknown; webkitSpeechRecognition?: new () => unknown })
        .SpeechRecognition ||
      (window as unknown as { webkitSpeechRecognition?: new () => unknown }).webkitSpeechRecognition;

    if (!SpeechRec) {
      const msg = 'Live browser microphone speech recognition is unavailable here; using demo voice query instead.';
      setCaption(msg);
      speakBrowserText(msg, currentLangMeta.speech_locale, 1);
      sendQuery(QUICK_CHIPS_BY_LANG[lang]?.[0] || QUICK_CHIPS_BY_LANG.en[0]);
      return;
    }

    const rec = new SpeechRec() as {
      lang: string;
      interimResults: boolean;
      onresult: (e: { results: { [k: number]: { [k: number]: { transcript: string } } } }) => void;
      onerror: () => void;
      onend: () => void;
      start: () => void;
    };
    rec.lang = currentLangMeta.speech_locale || 'en-IN';
    rec.interimResults = false;
    setListening(true);
    setCaption(`Listening in ${currentLangMeta.native_name} (${currentLangMeta.name})... Speak now.`);
    rec.onresult = (event) => {
      const transcript = event.results[0][0].transcript;
      setListening(false);
      setCaption(`Heard: "${transcript}"`);
      sendQuery(transcript);
    };
    rec.onerror = () => {
      setListening(false);
      const errMsg = 'Could not capture microphone audio. You can tap a quick chip or type below.';
      setCaption(errMsg);
      speakBrowserText(errMsg, currentLangMeta.speech_locale, 1);
    };
    rec.onend = () => setListening(false);
    rec.start();
  };

  const saveIntentsToStorage = (next: NavIntent[]) => {
    setNavIntents(next);
    localStorage.setItem(NAV_INTENTS_STORAGE_KEY, JSON.stringify(next));
  };

  if (!user) return null;

  const chips = QUICK_CHIPS_BY_LANG[lang] || QUICK_CHIPS_BY_LANG.en;

  return (
    <div className="space-y-6">
      <audio ref={audioRef} className="hidden" />

      <RoleBanner
        user={user}
        title="Audio-First Multilingual Voice Assistant (22 Indian Languages + English)"
        subtitle="Speak and listen in your language — grounded in live DB bids, mandi prices, rewards, and shipments."
      />

      {/* Top Audio-First Control Deck */}
      <div className="agri-card space-y-4 p-5">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div className="flex flex-wrap items-center gap-2">
            <SimulationBadge
              label={
                lastReply?.isDemoVoice
                  ? 'Demo voice (offline WAV)'
                  : `STT/TTS: ${currentLangMeta.stt_provider} / ${currentLangMeta.tts_provider}`
              }
            />
            <span className="rounded-full border border-agri-border px-3 py-1 text-xs font-semibold">
              {currentLangMeta.native_name} ({currentLangMeta.name}) • {currentLangMeta.tier}
            </span>
          </div>

          <div className="flex flex-wrap items-center gap-3 text-xs">
            <label className="flex cursor-pointer items-center gap-1.5 font-medium">
              <input
                type="checkbox"
                checked={saveRecording}
                onChange={(e) => setSaveRecording(e.target.checked)}
                className="rounded border-agri-border"
              />
              <ShieldCheck className="h-3.5 w-3.5 text-agri-emerald" />
              Save audio recording (opt-in)
            </label>
            {user.role === 'admin' && (
              <button
                type="button"
                onClick={() => setShowIntentModal(true)}
                className="agri-pill-btn border border-agri-border text-xs font-semibold"
              >
                <Edit3 className="h-3.5 w-3.5" /> Edit Voice Intents
              </button>
            )}
          </div>
        </div>

        {/* Text-only warning if selected language lacks server audio */}
        {currentLangMeta.tier === 'text_only' && (
          <div className="flex items-center gap-2 rounded-xl border border-amber-400/60 bg-amber-50 px-4 py-2.5 text-xs font-semibold text-amber-900 dark:bg-amber-950/40 dark:text-amber-200">
            <AlertTriangle className="h-4 w-4 shrink-0" />
            {TEXT_ONLY_NOTICES[lang] || TEXT_ONLY_NOTICES.en}
          </div>
        )}

        {/* Tap-to-Talk Mic + Waveform + Big Play / Replay / Slow Controls */}
        <div className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-agri-border bg-agri-ivory/70 p-4 dark:bg-black/20">
          <div className="flex items-center gap-4">
            <button
              type="button"
              onClick={toggleVoiceInput}
              className={`flex h-16 w-16 items-center justify-center rounded-full shadow-lg transition ${
                listening
                  ? 'animate-pulse bg-red-600 text-white'
                  : 'bg-agri-forest text-white hover:bg-agri-emerald'
              }`}
              title="Tap to Talk"
            >
              {listening ? <MicOff className="h-7 w-7" /> : <Mic className="h-7 w-7" />}
            </button>
            <div>
              <p className="font-display text-lg font-bold">
                {listening ? 'Listening... Tap to stop' : 'Tap Microphone to Speak'}
              </p>
              {/* Waveform */}
              <div className="mt-1 flex h-5 items-end gap-1">
                {[12, 20, 14, 22, 16, 10, 18].map((h, i) => (
                  <span
                    key={i}
                    style={{ height: listening ? `${h}px` : '6px' }}
                    className={`w-1.5 rounded-full transition-all duration-300 ${
                      listening ? 'animate-bounce bg-agri-gold' : 'bg-agri-border'
                    }`}
                  />
                ))}
                <span className="ml-2 text-xs text-agri-muted">
                  {listening ? 'Capturing voice...' : 'Auto-plays answers aloud'}
                </span>
              </div>
            </div>
          </div>

          {/* Big Play, Replay & Slow Buttons */}
          <div className="flex flex-wrap gap-2">
            <button
              type="button"
              disabled={!lastReply}
              onClick={() => lastReply && playTurnAudio(lastReply, 1)}
              className="agri-pill-btn bg-agri-forest px-4 py-2.5 text-sm font-semibold text-white disabled:opacity-40"
            >
              <Play className="h-4 w-4" /> Play
            </button>
            <button
              type="button"
              disabled={!lastReply}
              onClick={() => lastReply && playTurnAudio(lastReply, 1)}
              className="agri-pill-btn border border-agri-border px-4 py-2.5 text-sm font-semibold disabled:opacity-40"
            >
              <RotateCcw className="h-4 w-4" /> Replay
            </button>
            <button
              type="button"
              disabled={!lastReply}
              onClick={() => lastReply && playTurnAudio(lastReply, 0.75)}
              className="agri-pill-btn bg-agri-gold px-4 py-2.5 text-sm font-semibold text-agri-forest disabled:opacity-40"
            >
              <Gauge className="h-4 w-4" /> Slow (0.75x)
            </button>
          </div>
        </div>

        {/* On-Screen Captions */}
        <div className="rounded-xl border border-agri-border bg-agri-bg/60 px-4 py-3 text-sm">
          <span className="mr-2 text-xs font-bold uppercase text-agri-gold">Live Caption:</span>
          <span>{caption}</span>
        </div>

        {/* Money Action Confirmation Gate */}
        {pendingMoneyAction && (
          <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border-2 border-agri-gold bg-agri-gold/15 p-4 text-sm">
            <div>
              <p className="font-bold text-agri-forest dark:text-agri-gold">Confirm Money Action</p>
              <p>{pendingMoneyAction.summary}</p>
            </div>
            <div className="flex gap-2">
              <button
                type="button"
                onClick={executeConfirmedMoneyAction}
                className="agri-pill-btn bg-agri-forest text-xs font-semibold text-white"
              >
                <CheckCircle2 className="h-4 w-4" /> Confirm &amp; Proceed
              </button>
              <button
                type="button"
                onClick={() => setPendingMoneyAction(null)}
                className="agri-pill-btn border border-red-400 text-xs font-semibold text-red-700 dark:text-red-300"
              >
                <XCircle className="h-4 w-4" /> Cancel
              </button>
            </div>
          </div>
        )}

        {/* Quick Chips in Selected Language */}
        <div className="flex flex-wrap gap-2">
          {chips.map((p) => (
            <button
              key={p}
              type="button"
              onClick={() => sendQuery(p)}
              className="rounded-full border border-agri-border bg-agri-bg/50 px-3 py-1.5 text-xs font-medium hover:border-agri-gold"
            >
              <Sparkles className="mr-1 inline h-3 w-3 text-agri-gold" />
              {p}
            </button>
          ))}
        </div>
      </div>

      {/* Chat / Transcript Thread + Input */}
      <div className="agri-card space-y-4 p-5">
        <div className="max-h-[340px] space-y-3 overflow-y-auto pr-1">
          {turns.length === 0 && (
            <div className="rounded-2xl border border-dashed border-agri-border p-8 text-center text-sm text-agri-muted">
              <Bot className="mx-auto mb-2 h-8 w-8 text-agri-gold" />
              Tap the mic, pick a quick chip, or type a question in any of the 22 Indian languages.
            </div>
          )}
          {turns.map((turn, idx) => (
            <div
              key={idx}
              className={`rounded-2xl p-4 text-sm ${
                turn.role === 'user'
                  ? 'ml-auto max-w-xl bg-agri-primary text-white'
                  : 'mr-auto max-w-2xl border border-agri-border bg-agri-bg/60'
              }`}
            >
              <p className="whitespace-pre-line leading-relaxed">{turn.text}</p>
              {turn.fallbackNotice && (
                <p className="mt-2 rounded-lg bg-amber-500/15 px-2.5 py-1 text-xs font-semibold text-amber-800 dark:text-amber-200">
                  {turn.fallbackNotice}
                </p>
              )}
              {turn.meta && <p className="mt-2 text-[11px] opacity-75">{turn.meta}</p>}
            </div>
          ))}
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            sendQuery();
          }}
          className="flex flex-wrap gap-2"
        >
          <input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder={`Ask in ${currentLangMeta.native_name} (${currentLangMeta.name})...`}
            className="min-h-[46px] flex-1 rounded-full border border-agri-border bg-agri-bg/50 px-5 text-sm"
          />
          <button type="submit" disabled={loading} className="agri-btn-pill">
            <Send className="h-4 w-4" /> {loading ? 'Thinking...' : 'Ask'}
          </button>
        </form>
      </div>

      {/* Native-Script Language Picker Tiles (All 22 Scheduled Languages + English) */}
      <div className="agri-card p-5">
        <div className="flex items-center justify-between gap-2">
          <h2 className="flex items-center gap-2 font-display text-lg font-bold">
            <Globe2 className="h-5 w-5 text-agri-gold" /> Language Picker (22 Scheduled Indian Languages + English)
          </h2>
        </div>
        <div className="mt-3 grid gap-2.5 sm:grid-cols-3 lg:grid-cols-4">
          {languages.map((item) => {
            const selected = item.code === lang;
            return (
              <div
                key={item.code}
                onClick={() => setLang(item.code)}
                className={`cursor-pointer rounded-2xl border p-3 transition ${
                  selected ? 'border-agri-gold bg-agri-gold/15 shadow-sm' : 'border-agri-border hover:border-agri-gold/60'
                }`}
              >
                <div className="flex items-start justify-between gap-2">
                  <div>
                    <p className="font-bold text-base">{item.native_name}</p>
                    <p className="text-xs text-agri-muted">
                      {item.name} ({item.code})
                    </p>
                  </div>
                  <span
                    className={`rounded-full px-2 py-0.5 text-[10px] font-bold uppercase ${
                      item.tier === 'production'
                        ? 'bg-agri-emerald text-white'
                        : item.tier === 'beta'
                        ? 'bg-agri-gold/25 text-agri-forest dark:text-agri-gold'
                        : 'bg-gray-200 text-gray-700 dark:bg-gray-800 dark:text-gray-300'
                    }`}
                  >
                    {item.tier}
                  </span>
                </div>
                <div className="mt-2 flex items-center justify-between">
                  <button
                    type="button"
                    onClick={(e) => {
                      e.stopPropagation();
                      setLang(item.code);
                      handleHearSample(item);
                    }}
                    disabled={item.tier === 'text_only'}
                    className="inline-flex items-center gap-1 text-xs font-semibold text-agri-forest hover:underline disabled:opacity-40 dark:text-agri-gold"
                  >
                    <Volume2 className="h-3.5 w-3.5" />
                    {item.tier === 'text_only' ? 'Text only' : 'Hear sample'}
                  </button>
                </div>
              </div>
            );
          })}
        </div>
      </div>

      {/* Admin Editable Voice Navigation Intent Modal */}
      {showIntentModal && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/50 p-4">
          <div className="agri-card max-h-[85vh] w-full max-w-2xl overflow-y-auto p-6">
            <div className="flex items-center justify-between border-b border-agri-border pb-3">
              <h3 className="font-display text-xl font-bold">Editable Voice Navigation Intents</h3>
              <button
                type="button"
                onClick={() => setShowIntentModal(false)}
                className="text-xs font-bold underline"
              >
                Close
              </button>
            </div>
            <div className="mt-4 space-y-3">
              {navIntents.map((intent, idx) => (
                <div key={intent.id} className="rounded-xl border border-agri-border p-3 text-sm">
                  <div className="flex justify-between font-bold">
                    <span>{intent.label}</span>
                    <code className="text-xs text-agri-muted">{intent.route}</code>
                  </div>
                  <input
                    type="text"
                    value={intent.phrases}
                    onChange={(e) => {
                      const next = [...navIntents];
                      next[idx] = { ...intent, phrases: e.target.value };
                      saveIntentsToStorage(next);
                    }}
                    className="mt-2 w-full rounded-lg border border-agri-border bg-transparent px-3 py-1.5 text-xs"
                  />
                </div>
              ))}
            </div>
            <div className="mt-4 flex justify-end gap-2">
              <button
                type="button"
                onClick={() => saveIntentsToStorage(DEFAULT_NAV_INTENTS)}
                className="agri-pill-btn border border-agri-border text-xs font-semibold"
              >
                Reset Defaults
              </button>
              <button
                type="button"
                onClick={() => setShowIntentModal(false)}
                className="agri-pill-btn bg-agri-forest text-xs font-semibold text-white"
              >
                Done
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
};
