import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import en from '../i18n/en';
import hi from '../i18n/hi';
import te from '../i18n/te';
import ta from '../i18n/ta';
import kn from '../i18n/kn';
import ml from '../i18n/ml';
import mr from '../i18n/mr';

export const LANGUAGE_STORAGE_KEY = 'interia_language';

export const LANGUAGES = [
  { code: 'en', label: 'English', nativeLabel: 'English', shortLabel: 'EN' },
  { code: 'hi', label: 'Hindi', nativeLabel: 'हिन्दी', shortLabel: 'हिं' },
  { code: 'te', label: 'Telugu', nativeLabel: 'తెలుగు', shortLabel: 'తె' },
  { code: 'ta', label: 'Tamil', nativeLabel: 'தமிழ்', shortLabel: 'த' },
  { code: 'kn', label: 'Kannada', nativeLabel: 'ಕನ್ನಡ', shortLabel: 'ಕ' },
  { code: 'ml', label: 'Malayalam', nativeLabel: 'മലയാളം', shortLabel: 'മ' },
  { code: 'mr', label: 'Marathi', nativeLabel: 'मराठी', shortLabel: 'म' },
];

const DICTIONARIES = { en, hi, te, ta, kn, ml, mr };

function getNestedValue(obj, path) {
  if (!obj || !path) return undefined;
  return path.split('.').reduce((acc, part) => (acc && acc[part] !== undefined ? acc[part] : undefined), obj);
}

function interpolate(str, params) {
  if (!params || typeof str !== 'string') return str;
  return str.replace(/\{(\w+)\}/g, (_, key) =>
    params[key] !== undefined && params[key] !== null ? String(params[key]) : `{${key}}`
  );
}

const LanguageContext = createContext(null);

export function LanguageProvider({ children }) {
  const [language, setLanguageState] = useState(() => {
    try {
      const saved = window.localStorage.getItem(LANGUAGE_STORAGE_KEY);
      if (saved && DICTIONARIES[saved]) return saved;
    } catch {
      // Ignore storage access errors
    }
    return 'en';
  });

  const setLanguage = useCallback((nextLang) => {
    if (!DICTIONARIES[nextLang]) return;
    setLanguageState(nextLang);
    try {
      window.localStorage.setItem(LANGUAGE_STORAGE_KEY, nextLang);
    } catch {
      // Ignore storage access errors
    }
  }, []);

  useEffect(() => {
    if (typeof document !== 'undefined') {
      document.documentElement.lang = language;
    }
  }, [language]);

  const t = useCallback(
    (key, params) => {
      const dict = DICTIONARIES[language] || DICTIONARIES.en;
      const value = getNestedValue(dict, key);
      if (typeof value === 'string') return interpolate(value, params);
      const fallback = getNestedValue(DICTIONARIES.en, key);
      if (typeof fallback === 'string') return interpolate(fallback, params);
      return key;
    },
    [language]
  );

  const translateRoom = useCallback(
    (room) => {
      if (!room) return '';
      const key = String(room).trim().toLowerCase();
      const val = getNestedValue(DICTIONARIES[language], `domains.rooms.${key}`);
      if (typeof val === 'string') return val;
      const fb = getNestedValue(DICTIONARIES.en, `domains.rooms.${key}`);
      return typeof fb === 'string' ? fb : room;
    },
    [language]
  );

  const translateStyle = useCallback(
    (style) => {
      if (!style) return '';
      const val = DICTIONARIES[language]?.domains?.styles?.[style];
      if (typeof val === 'string') return val;
      return DICTIONARIES.en?.domains?.styles?.[style] || style;
    },
    [language]
  );

  const translateColour = useCallback(
    (colour) => {
      if (!colour) return '';
      const key = String(colour).trim().toLowerCase();
      return (
        DICTIONARIES[language]?.domains?.colours?.[key] ||
        DICTIONARIES.en?.domains?.colours?.[key] ||
        colour
      );
    },
    [language]
  );

  const translateBudgetTier = useCallback(
    (tier) => {
      if (!tier) return '—';
      return (
        DICTIONARIES[language]?.domains?.budgetTiers?.[tier] ||
        DICTIONARIES.en?.domains?.budgetTiers?.[tier] ||
        String(tier).replace(/_/g, ' ')
      );
    },
    [language]
  );

  const translateCategory = useCallback(
    (category) => {
      if (!category) return '';
      return (
        DICTIONARIES[language]?.domains?.categories?.[category] ||
        DICTIONARIES.en?.domains?.categories?.[category] ||
        String(category).replace(/_/g, ' ')
      );
    },
    [language]
  );

  const translateBudgetStatus = useCallback(
    (status) => {
      return (
        DICTIONARIES[language]?.domains?.budgetStatuses?.[status] ||
        DICTIONARIES.en?.domains?.budgetStatuses?.[status] ||
        status ||
        '—'
      );
    },
    [language]
  );

  const translateVerificationStatus = useCallback(
    (status) => {
      return (
        DICTIONARIES[language]?.domains?.verificationStatuses?.[status] ||
        DICTIONARIES.en?.domains?.verificationStatuses?.[status] ||
        DICTIONARIES[language]?.domains?.verificationStatuses?.indicative_estimate ||
        'Indicative estimate'
      );
    },
    [language]
  );

  const currentLanguage = useMemo(
    () => LANGUAGES.find((l) => l.code === language) || LANGUAGES[0],
    [language]
  );

  const value = useMemo(
    () => ({
      language,
      currentLanguage,
      setLanguage,
      t,
      languages: LANGUAGES,
      translateRoom,
      translateStyle,
      translateColour,
      translateBudgetTier,
      translateCategory,
      translateBudgetStatus,
      translateVerificationStatus,
    }),
    [
      language,
      currentLanguage,
      setLanguage,
      t,
      translateRoom,
      translateStyle,
      translateColour,
      translateBudgetTier,
      translateCategory,
      translateBudgetStatus,
      translateVerificationStatus,
    ]
  );

  return <LanguageContext.Provider value={value}>{children}</LanguageContext.Provider>;
}

export function useLanguage() {
  const ctx = useContext(LanguageContext);
  if (!ctx) {
    throw new Error('useLanguage must be used within a LanguageProvider');
  }
  return ctx;
}
