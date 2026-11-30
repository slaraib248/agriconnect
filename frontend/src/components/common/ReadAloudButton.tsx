import React, { useState } from 'react';
import { Volume2, VolumeX } from 'lucide-react';
import { useTranslation } from 'react-i18next';

interface ReadAloudButtonProps {
  text: string;
  label?: string;
  className?: string;
}

export const ReadAloudButton: React.FC<ReadAloudButtonProps> = ({
  text,
  label = 'Read aloud',
  className = '',
}) => {
  const { i18n } = useTranslation();
  const [speaking, setSpeaking] = useState(false);

  const toggleSpeak = () => {
    if (!('speechSynthesis' in window)) return;
    if (speaking) {
      window.speechSynthesis.cancel();
      setSpeaking(false);
      return;
    }
    window.speechSynthesis.cancel();
    const utter = new SpeechSynthesisUtterance(text);
    const langMap: Record<string, string> = {
      en: 'en-IN',
      kn: 'kn-IN',
      hi: 'hi-IN',
      ta: 'ta-IN',
      te: 'te-IN',
      ml: 'ml-IN',
      mr: 'mr-IN',
      gu: 'gu-IN',
      bn: 'bn-IN',
      pa: 'pa-IN',
      ur: 'ur-IN',
    };
    utter.lang = langMap[i18n.language] || 'en-IN';
    utter.onend = () => setSpeaking(false);
    utter.onerror = () => setSpeaking(false);
    setSpeaking(true);
    window.speechSynthesis.speak(utter);
  };

  return (
    <button
      type="button"
      onClick={toggleSpeak}
      title={label}
      className={`inline-flex items-center gap-1.5 rounded-full border border-agri-border bg-agri-ivory/80 px-3 py-1 text-xs font-semibold text-agri-forest transition hover:border-agri-gold dark:bg-black/20 dark:text-agri-gold ${className}`}
    >
      {speaking ? <VolumeX className="h-3.5 w-3.5" /> : <Volume2 className="h-3.5 w-3.5" />}
      {speaking ? 'Stop' : label}
    </button>
  );
};
