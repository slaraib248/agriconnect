import React, { createContext, useContext, useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';

import api from '../services/api';
import { AuthTokenResponse, UserProfile, UserRole } from '../types/auth';

interface VerifyParams {
  mobile: string;
  role: UserRole;
  otp: string;
  fullName?: string;
  preferredLanguage: string;
  district?: string;
}

interface AuthContextValue {
  user: UserProfile | null;
  token: string | null;
  loading: boolean;
  loginWithOtp: (params: VerifyParams) => Promise<AuthTokenResponse>;
  logout: () => void;
  setAppLanguage: (code: string) => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const { i18n } = useTranslation();
  const [token, setToken] = useState<string | null>(() => localStorage.getItem('agri_token'));
  const [user, setUser] = useState<UserProfile | null>(null);
  const [loading, setLoading] = useState<boolean>(Boolean(localStorage.getItem('agri_token')));

  useEffect(() => {
    if (!token) {
      setLoading(false);
      return;
    }
    api
      .get<UserProfile>('/auth/me')
      .then((res) => {
        setUser(res.data);
        if (res.data.preferred_language) {
          i18n.changeLanguage(res.data.preferred_language);
          localStorage.setItem('agri_lang', res.data.preferred_language);
        }
      })
      .catch(() => {
        localStorage.removeItem('agri_token');
        setToken(null);
        setUser(null);
      })
      .finally(() => setLoading(false));
  }, [token, i18n]);

  const loginWithOtp = async (params: VerifyParams): Promise<AuthTokenResponse> => {
    const res = await api.post<AuthTokenResponse>('/auth/verify-otp', {
      mobile: params.mobile,
      role: params.role,
      otp: params.otp,
      full_name: params.fullName || undefined,
      preferred_language: params.preferredLanguage,
      district: params.district || 'Shivamogga',
    });
    localStorage.setItem('agri_token', res.data.access_token);
    localStorage.setItem('agri_lang', res.data.user.preferred_language);
    i18n.changeLanguage(res.data.user.preferred_language);
    setToken(res.data.access_token);
    setUser(res.data.user);
    return res.data;
  };

  const logout = () => {
    localStorage.removeItem('agri_token');
    setToken(null);
    setUser(null);
  };

  const setAppLanguage = async (code: string) => {
    i18n.changeLanguage(code);
    localStorage.setItem('agri_lang', code);
    if (token) {
      try {
        const res = await api.patch<UserProfile>('/auth/me', { preferred_language: code });
        setUser(res.data);
      } catch {
        // Keep local language active even if offline
      }
    }
  };

  return (
    <AuthContext.Provider value={{ user, token, loading, loginWithOtp, logout, setAppLanguage }}>
      {children}
    </AuthContext.Provider>
  );
};

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider');
  return ctx;
}
