import React, { useState } from 'react';
import { FileDown } from 'lucide-react';
import { useNavigate } from 'react-router-dom';

import api from '../../services/api';

interface DocDownloadPillProps {
  label?: string;
  queryParams: Record<string, string | number | undefined>;
}

export const DocDownloadPill: React.FC<DocDownloadPillProps> = ({
  label = 'Invoice / Receipt PDF',
  queryParams,
}) => {
  const navigate = useNavigate();
  const [busy, setBusy] = useState(false);

  const handleClick = async () => {
    setBusy(true);
    try {
      const res = await api.get('/documents', { params: queryParams });
      const docs = res.data as { id: number; signed_pdf_url?: string }[];
      if (docs.length > 0 && docs[0].signed_pdf_url) {
        window.open(docs[0].signed_pdf_url, '_blank', 'noopener,noreferrer');
      } else if (docs.length > 0) {
        navigate(`/app/invoices/${docs[0].id}`);
      } else {
        navigate('/app/invoices');
      }
    } finally {
      setBusy(false);
    }
  };

  return (
    <button
      type="button"
      disabled={busy}
      onClick={handleClick}
      className="inline-flex items-center gap-1 rounded-full border border-agri-gold/60 bg-agri-gold/15 px-3 py-1 text-[11px] font-bold text-agri-ink hover:bg-agri-gold/30"
    >
      <FileDown className="h-3.5 w-3.5 text-agri-gold" />
      {busy ? 'Opening...' : label}
    </button>
  );
};
