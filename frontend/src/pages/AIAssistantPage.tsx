import React, { useState } from 'react';
import { Bot, Compass, Mic, MicOff, Send, Volume2 } from 'lucide-react';
import { Link, useNavigate } from 'react-router-dom';

import { RoleBanner } from '../components/common/RoleBanner';
import { useAuth } from '../context/AuthContext';
import { ACTIVE_LANGUAGES } from '../i18n/languages';
import api from '../services/api';

interface ChatMessage {
  sender: 'user' | 'ai';
  text: string;
  lang: string;
  evidence?: Record<string, unknown>;
}

const SAMPLE_PROMPTS = [
  { lang: 'en', label: '200 kg Tomatoes in Shivamogga', text: 'I have 200 kg of tomatoes in Shivamogga. Where can I sell them?' },
  { lang: 'kn', label: 'ಕನ್ನಡ: ಟೊಮೇಟೊ ಉತ್ತಮ ಬೆಲೆ', text: 'ನನ್ನ ಟೊಮೇಟೊಗೆ ಉತ್ತಮ ಬೆಲೆ ಎಲ್ಲಿ ಸಿಗುತ್ತದೆ?' },
  { lang: 'hi', label: 'हिन्दी: टमाटर की कीमत', text: 'शिवमोग्गा में 200 किलो टमाटर बेचने के लिए सबसे अच्छा बाजार कौन सा है?' },
  { lang: 'en', label: 'Check Reward Points', text: 'How many reward points do I have?' },
];

export const AIAssistantPage: React.FC = () => {
  const { user } = useAuth();
  const navigate = useNavigate();
  const [lang, setLang] = useState(user?.preferred_language || 'en');
  const [input, setInput] = useState('');
  const [listening, setListening] = useState(false);
  const [loading, setLoading] = useState(false);
  const [messages, setMessages] = useState<ChatMessage[]>([
    {
      sender: 'ai',
      lang: user?.preferred_language || 'en',
      text: 'Ask me about live bids, market prices after transport, reward points, or shipments in English, Kannada, or Hindi. Tap the mic to speak!',
    },
  ]);

  if (!user) return null;

  const speechLocale = ACTIVE_LANGUAGES.find((l) => l.code === lang)?.speechLocale || 'en-IN';

  const speakText = (text: string, code: string) => {
    if (typeof window === 'undefined' || !('speechSynthesis' in window)) return;
    window.speechSynthesis.cancel();
    const utter = new SpeechSynthesisUtterance(text);
    utter.lang = ACTIVE_LANGUAGES.find((l) => l.code === code)?.speechLocale || 'en-IN';
    window.speechSynthesis.speak(utter);
  };

  const sendQuery = async (queryText: string, overrideLang?: string) => {
    const clean = queryText.trim();
    if (!clean) return;
    const useLang = overrideLang || lang;
    const lower = clean.toLowerCase();
    if (lower.startsWith('open ') || lower.startsWith('go to ')) {
      if (lower.includes('bid') || lower.includes('market')) {
        navigate(user.role === 'buyer' ? '/app/marketplace' : '/app/bids');
        return;
      }
      if (lower.includes('add crop')) {
        navigate('/app/add-crop');
        return;
      }
      if (lower.includes('wallet')) {
        navigate('/app/wallet');
        return;
      }
      if (lower.includes('logistics') || lower.includes('transport')) {
        navigate('/app/logistics');
        return;
      }
    }
    setMessages((prev) => [...prev, { sender: 'user', text: clean, lang: useLang }]);
    setInput('');
    setLoading(true);
    try {
      const res = await api.post('/ai/chat', { message: clean, language: useLang });
      const reply: ChatMessage = {
        sender: 'ai',
        text: res.data.answer,
        lang: res.data.language,
        evidence: res.data.tool_evidence,
      };
      setMessages((prev) => [...prev, reply]);
      speakText(res.data.answer, res.data.language);
    } finally {
      setLoading(false);
    }
  };

  const startVoiceInput = () => {
    const win = window as unknown as {
      SpeechRecognition?: new () => { lang: string; onresult: (e: { results: { [i: number]: { [j: number]: { transcript: string } } } }) => void; onend: () => void; start: () => void };
      webkitSpeechRecognition?: new () => { lang: string; onresult: (e: { results: { [i: number]: { [j: number]: { transcript: string } } } }) => void; onend: () => void; start: () => void };
    };
    const Rec = win.SpeechRecognition || win.webkitSpeechRecognition;
    if (!Rec) {
      setMessages((prev) => [
        ...prev,
        {
          sender: 'ai',
          lang,
          text: 'Browser Web Speech STT is unavailable here — please type your question or tap a quick sample prompt below.',
        },
      ]);
      return;
    }
    const rec = new Rec();
    rec.lang = speechLocale;
    setListening(true);
    rec.onresult = (event) => {
      const transcript = event.results[0][0].transcript;
      setInput(transcript);
      sendQuery(transcript);
    };
    rec.onend = () => setListening(false);
    rec.start();
  };

  return (
    <div className="space-y-6">
      <RoleBanner
        user={user}
        title="LangGraph AI & Multilingual Voice Advisor"
        subtitle="Tool-grounded advice in English, Kannada & Hindi — never invents live bids or prices."
      />

      {/* Quick Prompts & Language Selector */}
      <div className="agri-card flex flex-wrap items-center justify-between gap-3 p-4">
        <div className="flex flex-wrap gap-2">
          {SAMPLE_PROMPTS.map((p) => (
            <button
              key={p.label}
              type="button"
              onClick={() => {
                setLang(p.lang);
                sendQuery(p.text, p.lang);
              }}
              className="rounded-full border border-agri-border bg-agri-bg/60 px-3.5 py-2 text-xs font-semibold hover:border-agri-gold"
            >
              {p.label}
            </button>
          ))}
        </div>

        <select
          value={lang}
          onChange={(e) => setLang(e.target.value)}
          className="min-h-[44px] rounded-xl border border-agri-border bg-agri-bg/50 px-3 text-xs font-bold"
        >
          {ACTIVE_LANGUAGES.map((l) => (
            <option key={l.code} value={l.code}>
              Voice / Reply: {l.nativeName}
            </option>
          ))}
        </select>
      </div>

      {/* Voice Navigation Hints */}
      <div className="agri-card flex flex-wrap items-center justify-between gap-2 px-4 py-3 text-xs">
        <span className="flex items-center gap-1.5 font-semibold text-agri-muted">
          <Compass className="h-4 w-4 text-agri-gold" />
          Voice Navigation Hints (say &ldquo;Open Live Bids&rdquo; or tap):
        </span>
        <div className="flex flex-wrap gap-2">
          <Link to={user.role === 'buyer' ? '/app/marketplace' : '/app/bids'} className="rounded-full border border-agri-border px-3 py-1 font-semibold hover:border-agri-gold">
            Live Bids
          </Link>
          {user.role === 'farmer' && (
            <Link to="/app/add-crop" className="rounded-full border border-agri-border px-3 py-1 font-semibold hover:border-agri-gold">
              Add Crop
            </Link>
          )}
          <Link to="/app/market-intel" className="rounded-full border border-agri-border px-3 py-1 font-semibold hover:border-agri-gold">
            Market Intelligence
          </Link>
          <Link to="/app/logistics" className="rounded-full border border-agri-border px-3 py-1 font-semibold hover:border-agri-gold">
            Track Shipment
          </Link>
        </div>
      </div>

      {/* Chat Thread */}
      <div className="agri-card flex flex-col gap-4 p-5">
        <div className="max-h-[420px] space-y-3 overflow-y-auto pr-1">
          {messages.map((m, idx) => (
            <div
              key={idx}
              className={`flex flex-col rounded-2xl p-4 text-sm ${
                m.sender === 'user'
                  ? 'ml-auto max-w-xl bg-agri-primary text-white'
                  : 'mr-auto max-w-2xl border border-agri-border bg-agri-bg/60 text-agri-ink'
              }`}
            >
              <div className="flex items-center justify-between gap-2 pb-1 text-[11px] opacity-80">
                <span className="flex items-center gap-1 font-bold">
                  <Bot className="h-3.5 w-3.5" /> {m.sender === 'user' ? 'You' : `AgriConnect AI (${m.lang.toUpperCase()})`}
                </span>
                {m.sender === 'ai' && (
                  <button
                    type="button"
                    onClick={() => speakText(m.text, m.lang)}
                    className="inline-flex items-center gap-1 rounded-full bg-agri-gold/25 px-2 py-0.5 text-[10px] font-bold text-agri-ink"
                  >
                    <Volume2 className="h-3 w-3" /> Speak
                  </button>
                )}
              </div>
              <p className="whitespace-pre-line">{m.text}</p>
            </div>
          ))}
          {loading && <p className="text-xs italic text-agri-muted">Querying live bids, mandi prices & ML forecast...</p>}
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            sendQuery(input);
          }}
          className="flex flex-wrap gap-2 border-t border-agri-border pt-4"
        >
          <button
            type="button"
            onClick={startVoiceInput}
            className={`flex min-h-[48px] items-center gap-1.5 rounded-full px-4 text-xs font-bold ${
              listening ? 'bg-[#b23a2b] text-white' : 'agri-btn-gold'
            }`}
          >
            {listening ? <MicOff className="h-4 w-4" /> : <Mic className="h-4 w-4" />}
            {listening ? 'Listening...' : 'Speak'}
          </button>
          <input
            value={input}
            onChange={(e) => setInput(e.target.value)}
            placeholder="Ask in English, ಕನ್ನಡ, or हिन्दी..."
            className="min-h-[48px] flex-1 rounded-full border border-agri-border bg-agri-bg/40 px-5 text-sm focus:outline-none"
          />
          <button type="submit" disabled={loading} className="agri-btn-pill px-6">
            <Send className="h-4 w-4" /> Ask AI
          </button>
        </form>
      </div>
    </div>
  );
};
