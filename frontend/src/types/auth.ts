export type UserRole =
  | 'farmer'
  | 'buyer'
  | 'logistics'
  | 'trading_centre'
  | 'admin';

export interface UserProfile {
  id: number;
  mobile: string;
  role: UserRole;
  full_name: string;
  preferred_language: string;
  is_verified: boolean;
  is_active: boolean;
  is_free_tier: boolean;
  role_details: Record<string, unknown>;
}

export interface AuthTokenResponse {
  access_token: string;
  token_type: string;
  is_new_user: boolean;
  is_simulated_auth: boolean;
  user: UserProfile;
}

export interface DemoAccountPreset {
  role: UserRole;
  mobile: string;
  fullName: string;
  language: string;
  subtitle: string;
}

export const DEMO_ACCOUNT_PRESETS: DemoAccountPreset[] = [
  {
    role: 'farmer',
    mobile: '9845000001',
    fullName: 'Ramesh Gowda',
    language: 'kn',
    subtitle: 'Shivamogga • Always Free',
  },
  {
    role: 'buyer',
    mobile: '9845000002',
    fullName: 'Priya FreshMart Traders',
    language: 'en',
    subtitle: 'Bengaluru Wholesaler',
  },
  {
    role: 'logistics',
    mobile: '9845000003',
    fullName: 'Malnad Cold-Chain Logistics',
    language: 'kn',
    subtitle: 'Refrigerated Fleet',
  },
  {
    role: 'trading_centre',
    mobile: '9845000004',
    fullName: 'Shivamogga APMC Hub',
    language: 'kn',
    subtitle: 'Bulk & Cold Storage',
  },
  {
    role: 'admin',
    mobile: '9845000005',
    fullName: 'JNNCE Platform Admin',
    language: 'en',
    subtitle: 'Governance & Audits',
  },
];
