import React, { useCallback, useEffect, useState } from 'react';
import { Star } from 'lucide-react';

import { RoleBanner } from '../components/common/RoleBanner';
import { useAuth } from '../context/AuthContext';
import api from '../services/api';

interface ReviewItem {
  id: number;
  reviewer_name: string;
  reviewer_role: string;
  reviewee_name: string;
  reviewee_role: string;
  rating: number;
  comment: string;
  created_at: string;
}

interface Candidate {
  user_id: number;
  name: string;
  role: string;
  transaction_id: number | null;
  shipment_id: number | null;
  label: string;
}

export const ReviewsPage: React.FC = () => {
  const { user } = useAuth();
  const isLogisticsOnly = user?.role === 'logistics';
  const isCentreOnly = user?.role === 'trading_centre';
  const [scope, setScope] = useState<'logistics' | 'trading_centre' | 'all'>(
    isCentreOnly ? 'trading_centre' : isLogisticsOnly ? 'logistics' : 'all'
  );
  const [reviews, setReviews] = useState<ReviewItem[]>([]);
  const [candidates, setCandidates] = useState<Candidate[]>([]);
  const [selectedIdx, setSelectedIdx] = useState('0');
  const [rating, setRating] = useState('5');
  const [comment, setComment] = useState('');
  const [msg, setMsg] = useState('');

  const load = useCallback(async () => {
    const effectiveScope = isLogisticsOnly ? 'logistics' : isCentreOnly ? 'trading_centre' : scope;
    const [rRes, cRes] = await Promise.all([
      api.get<ReviewItem[]>('/reviews', { params: { scope: effectiveScope } }),
      api.get<Candidate[]>('/reviews/eligible-counterparties'),
    ]);
    setReviews(rRes.data);
    setCandidates(cRes.data);
  }, [scope, isLogisticsOnly, isCentreOnly]);

  useEffect(() => {
    load();
  }, [load]);

  if (!user) return null;

  const submitReview = async (e: React.FormEvent) => {
    e.preventDefault();
    const cand = candidates[Number(selectedIdx)];
    if (!cand) return;
    await api.post('/reviews', {
      reviewee_id: cand.user_id,
      rating: Number(rating),
      comment,
      transaction_id: cand.transaction_id,
      shipment_id: cand.shipment_id,
    });
    setComment('');
    setMsg('Verified review submitted!');
    load();
  };

  return (
    <div className="space-y-6">
      <RoleBanner
        user={user}
        title="Role-Scoped Verified Reviews"
        subtitle="Only users who completed a paid trade or delivered shipment together can review each other."
      />

      <div className="flex flex-wrap gap-2">
        {!isLogisticsOnly && !isCentreOnly && (
          <button
            type="button"
            onClick={() => setScope('all')}
            className={scope === 'all' ? 'agri-btn-pill text-xs' : 'agri-btn-gold text-xs'}
          >
            All Verified Trade & Logistics
          </button>
        )}
        {!isCentreOnly && (
          <button
            type="button"
            onClick={() => setScope('logistics')}
            className={scope === 'logistics' || isLogisticsOnly ? 'agri-btn-pill text-xs' : 'agri-btn-gold text-xs'}
          >
            Logistics Partner Reviews
          </button>
        )}
        {!isLogisticsOnly && (
          <button
            type="button"
            onClick={() => setScope('trading_centre')}
            className={scope === 'trading_centre' || isCentreOnly ? 'agri-btn-pill text-xs' : 'agri-btn-gold text-xs'}
          >
            Trading Centre Reviews
          </button>
        )}
      </div>

      {msg && (
        <div className="rounded-xl border border-agri-emerald/40 bg-agri-emerald/15 p-3 text-sm font-semibold">
          {msg}
        </div>
      )}

      {candidates.length > 0 && (
        <form onSubmit={submitReview} className="agri-card space-y-3 p-5">
          <h2 className="font-display text-lg font-bold">Leave a Transaction-Verified Review</h2>
          <div className="grid gap-3 sm:grid-cols-3">
            <select
              value={selectedIdx}
              onChange={(e) => setSelectedIdx(e.target.value)}
              className="min-h-[46px] rounded-xl border border-agri-border bg-agri-bg/40 px-3 text-sm sm:col-span-2"
            >
              {candidates.map((c, idx) => (
                <option key={`${c.user_id}-${idx}`} value={idx}>
                  {c.label}
                </option>
              ))}
            </select>
            <select
              value={rating}
              onChange={(e) => setRating(e.target.value)}
              className="min-h-[46px] rounded-xl border border-agri-border bg-agri-bg/40 px-3 text-sm"
            >
              {[5, 4, 3, 2, 1].map((n) => (
                <option key={n} value={n}>
                  {n} Stars
                </option>
              ))}
            </select>
          </div>
          <textarea
            required
            rows={2}
            value={comment}
            onChange={(e) => setComment(e.target.value)}
            placeholder="Share verified delivery or trading centre feedback..."
            className="w-full rounded-xl border border-agri-border bg-agri-bg/40 p-3 text-sm"
          />
          <button type="submit" className="agri-btn-pill text-xs">
            Submit Verified Review
          </button>
        </form>
      )}

      <div className="space-y-3">
        {reviews.map((r) => (
          <div key={r.id} className="agri-card p-4">
            <div className="flex items-center justify-between">
              <p className="font-display text-base font-bold">
                {r.reviewee_name} ({r.reviewee_role.replace('_', ' ')})
              </p>
              <span className="inline-flex items-center gap-1 rounded-full bg-agri-gold/20 px-2.5 py-0.5 text-xs font-bold">
                <Star className="h-3.5 w-3.5 fill-current text-agri-gold" /> {r.rating}/5
              </span>
            </div>
            <p className="mt-1 text-sm">{r.comment}</p>
            <p className="mt-1 text-xs text-agri-muted">
              Verified review by {r.reviewer_name} ({r.reviewer_role})
            </p>
          </div>
        ))}
        {reviews.length === 0 && (
          <div className="agri-card p-6 text-center text-sm text-agri-muted">
            No {scope.replace('_', ' ')} reviews posted yet. Complete a trade or delivery to submit the first verified review.
          </div>
        )}
      </div>
    </div>
  );
};
