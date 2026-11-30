import React, { useState } from 'react';
import { CheckCircle2, ImagePlus, Sprout, Timer } from 'lucide-react';
import { useNavigate } from 'react-router-dom';

import { RoleBanner } from '../components/common/RoleBanner';
import { useAuth } from '../context/AuthContext';
import api from '../services/api';

const SAMPLE_IMAGES: Record<string, string> = {
  Tomato: 'https://images.unsplash.com/photo-1592924357228-91a4daadcfea?auto=format&fit=crop&w=800&q=80',
  Banana: 'https://images.unsplash.com/photo-1571771894821-ce9b6c11b08e?auto=format&fit=crop&w=800&q=80',
  Arecanut: 'https://images.unsplash.com/photo-1509440159596-0249088772ff?auto=format&fit=crop&w=800&q=80',
  Onion: 'https://images.unsplash.com/photo-1618512496248-a07fe83aa8cb?auto=format&fit=crop&w=800&q=80',
};

export const AddCropPage: React.FC = () => {
  const { user } = useAuth();
  const navigate = useNavigate();

  const defaultHarvest = new Date(Date.now() + 3 * 86400000).toISOString().slice(0, 10);
  const [cropName, setCropName] = useState('Tomato');
  const [category, setCategory] = useState('Vegetables');
  const [quantity, setQuantity] = useState('200');
  const [unit, setUnit] = useState('kg');
  const [grade, setGrade] = useState('A');
  const [harvestDate, setHarvestDate] = useState(defaultHarvest);
  const [expectedPrice, setExpectedPrice] = useState('23');
  const [minimumPrice, setMinimumPrice] = useState('18');
  const [locationName, setLocationName] = useState('Shivamogga');
  const [description, setDescription] = useState('Fresh vine-ripened Nati tomatoes ready for direct buyer bidding.');
  const [isPerishable, setIsPerishable] = useState(true);
  const [imageUrl, setImageUrl] = useState(SAMPLE_IMAGES.Tomato);
  const [statusMsg, setStatusMsg] = useState('');
  const [errMsg, setErrMsg] = useState('');
  const [submitting, setSubmitting] = useState(false);

  if (!user) return null;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrMsg('');
    setStatusMsg('');
    setSubmitting(true);
    try {
      await api.post('/crops', {
        crop_name: cropName,
        category,
        quantity: Number(quantity),
        unit,
        grade,
        harvest_date: harvestDate,
        expected_price: Number(expectedPrice),
        minimum_price: Number(minimumPrice),
        location_name: locationName,
        description,
        is_perishable: isPerishable,
        early_order_enabled: isPerishable,
        image_urls: imageUrl ? [imageUrl] : [],
      });
      setStatusMsg('Crop listed successfully (+20 loyalty points awarded)! Redirecting to Live Bids...');
      setTimeout(() => navigate('/app/bids'), 900);
    } catch (err: unknown) {
      const detail = (err as { response?: { data?: { detail?: string } } })?.response?.data?.detail;
      setErrMsg(detail || 'Failed to publish crop listing.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="space-y-6">
      <RoleBanner
        user={user}
        title="Add Crop Listing"
        subtitle="Zero platform fees for farmers — list fresh or upcoming perishable harvests."
      />

      <form onSubmit={handleSubmit} className="agri-card space-y-5 p-6">
        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
          <div>
            <label className="text-xs font-semibold text-agri-muted">Crop Name</label>
            <input
              required
              value={cropName}
              onChange={(e) => {
                setCropName(e.target.value);
                if (SAMPLE_IMAGES[e.target.value]) setImageUrl(SAMPLE_IMAGES[e.target.value]);
              }}
              className="mt-1.5 min-h-[48px] w-full rounded-xl border border-agri-border bg-agri-bg/40 px-4 text-sm"
            />
          </div>
          <div>
            <label className="text-xs font-semibold text-agri-muted">Category</label>
            <select
              value={category}
              onChange={(e) => setCategory(e.target.value)}
              className="mt-1.5 min-h-[48px] w-full rounded-xl border border-agri-border bg-agri-bg/40 px-3 text-sm"
            >
              <option value="Vegetables">Vegetables</option>
              <option value="Fruits">Fruits</option>
              <option value="Grains">Grains</option>
              <option value="Plantation">Plantation / Spices</option>
            </select>
          </div>
          <div>
            <label className="text-xs font-semibold text-agri-muted">Quality Grade</label>
            <select
              value={grade}
              onChange={(e) => setGrade(e.target.value)}
              className="mt-1.5 min-h-[48px] w-full rounded-xl border border-agri-border bg-agri-bg/40 px-3 text-sm"
            >
              <option value="A">Grade A (Premium)</option>
              <option value="Organic">Organic Certified</option>
              <option value="B">Grade B (Standard)</option>
            </select>
          </div>

          <div>
            <label className="text-xs font-semibold text-agri-muted">Quantity</label>
            <input
              type="number"
              min="1"
              required
              value={quantity}
              onChange={(e) => setQuantity(e.target.value)}
              className="mt-1.5 min-h-[48px] w-full rounded-xl border border-agri-border bg-agri-bg/40 px-4 text-sm"
            />
          </div>
          <div>
            <label className="text-xs font-semibold text-agri-muted">Unit</label>
            <select
              value={unit}
              onChange={(e) => setUnit(e.target.value)}
              className="mt-1.5 min-h-[48px] w-full rounded-xl border border-agri-border bg-agri-bg/40 px-3 text-sm"
            >
              <option value="kg">kg</option>
              <option value="quintal">quintal</option>
              <option value="crate">crate</option>
            </select>
          </div>
          <div>
            <label className="text-xs font-semibold text-agri-muted">Harvest Date</label>
            <input
              type="date"
              required
              value={harvestDate}
              onChange={(e) => setHarvestDate(e.target.value)}
              className="mt-1.5 min-h-[48px] w-full rounded-xl border border-agri-border bg-agri-bg/40 px-4 text-sm"
            />
          </div>

          <div>
            <label className="text-xs font-semibold text-agri-muted">Expected Price (₹ / unit)</label>
            <input
              type="number"
              step="0.5"
              required
              value={expectedPrice}
              onChange={(e) => setExpectedPrice(e.target.value)}
              className="mt-1.5 min-h-[48px] w-full rounded-xl border border-agri-border bg-agri-bg/40 px-4 text-sm"
            />
          </div>
          <div>
            <label className="text-xs font-semibold text-agri-muted">Minimum Price (₹ / unit)</label>
            <input
              type="number"
              step="0.5"
              required
              value={minimumPrice}
              onChange={(e) => setMinimumPrice(e.target.value)}
              className="mt-1.5 min-h-[48px] w-full rounded-xl border border-agri-border bg-agri-bg/40 px-4 text-sm"
            />
          </div>
          <div>
            <label className="text-xs font-semibold text-agri-muted">Farm Location</label>
            <input
              required
              value={locationName}
              onChange={(e) => setLocationName(e.target.value)}
              className="mt-1.5 min-h-[48px] w-full rounded-xl border border-agri-border bg-agri-bg/40 px-4 text-sm"
            />
          </div>
        </div>

        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <label className="flex items-center gap-1.5 text-xs font-semibold text-agri-muted">
              <ImagePlus className="h-4 w-4" /> Produce Image URL or Upload
            </label>
            <input
              value={imageUrl}
              onChange={(e) => setImageUrl(e.target.value)}
              placeholder="https://... or upload below"
              className="mt-1.5 min-h-[48px] w-full rounded-xl border border-agri-border bg-agri-bg/40 px-4 text-sm"
            />
            <div className="mt-2 flex items-center gap-3">
              <input
                type="file"
                accept="image/*"
                onChange={(e) => {
                  const file = e.target.files?.[0];
                  if (!file) return;
                  const reader = new FileReader();
                  reader.onload = () => {
                    if (typeof reader.result === 'string') setImageUrl(reader.result);
                  };
                  reader.readAsDataURL(file);
                }}
                className="text-xs text-agri-muted file:mr-2 file:rounded-full file:border-0 file:bg-agri-primary/15 file:px-3 file:py-1.5 file:text-xs file:font-semibold file:text-agri-primary"
              />
              {imageUrl && (
                <img src={imageUrl} alt="Preview" className="h-10 w-10 rounded-lg border border-agri-border object-cover" />
              )}
            </div>
          </div>

          <label className="flex cursor-pointer items-center gap-3 rounded-2xl border border-agri-gold/40 bg-agri-gold/10 p-4">
            <input
              type="checkbox"
              checked={isPerishable}
              onChange={(e) => setIsPerishable(e.target.checked)}
              className="h-5 w-5 accent-[#16452d]"
            />
            <div>
              <p className="flex items-center gap-1.5 text-sm font-bold text-agri-ink">
                <Timer className="h-4 w-4 text-agri-gold" /> Perishable Crop & Early Order Eligible
              </p>
              <p className="text-xs text-agri-muted">
                Allows buyers to pre-book before harvest (20% wallet hold) & alerts Cold-Chain Logistics.
              </p>
            </div>
          </label>
        </div>

        <div>
          <label className="text-xs font-semibold text-agri-muted">Harvest Notes</label>
          <textarea
            rows={2}
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            className="mt-1.5 w-full rounded-xl border border-agri-border bg-agri-bg/40 p-3 text-sm"
          />
        </div>

        {statusMsg && (
          <div className="flex items-center gap-2 rounded-xl border border-agri-emerald/40 bg-agri-emerald/15 p-3 text-sm font-semibold">
            <CheckCircle2 className="h-5 w-5 text-agri-emerald" /> {statusMsg}
          </div>
        )}
        {errMsg && (
          <div className="rounded-xl border border-agri-danger/40 bg-agri-danger/10 p-3 text-sm text-agri-danger">
            {errMsg}
          </div>
        )}

        <button type="submit" disabled={submitting} className="agri-btn-pill">
          <Sprout className="h-5 w-5" />
          {submitting ? 'Publishing...' : 'Publish Crop Listing (+20 pts)'}
        </button>
      </form>
    </div>
  );
};
