import { AlertCircle, CheckCircle2, Info, X } from 'lucide-react';
import { useLanguage } from '../context/LanguageContext';

export default function StatusAlert({ type = 'error', title, message, onDismiss, className = '' }) {
  const { t } = useLanguage();
  if (!message) return null;

  const styles = {
    error: {
      wrap: 'bg-[#F8ECEB] border-[#C98A86] text-[#6B1D1A]',
      Icon: AlertCircle,
    },
    warning: {
      wrap: 'bg-[#F6F1E4] border-[#C9B37D] text-[#5E4713]',
      Icon: Info,
    },
    success: {
      wrap: 'bg-[#EAF1EC] border-[#8FB299] text-[#1E462B]',
      Icon: CheckCircle2,
    },
    info: {
      wrap: 'bg-[#ECEBE8] border-[#B8B6B0] text-[#2F2F2E]',
      Icon: Info,
    },
  };

  const { wrap, Icon } = styles[type] || styles.info;

  return (
    <div className={`border px-4 py-3 text-sm flex items-start gap-3 ${wrap} ${className}`}>
      <Icon className="w-4 h-4 mt-0.5 shrink-0" />
      <div className="flex-1 min-w-0">
        {title && <p className="font-semibold text-xs uppercase tracking-wider mb-0.5">{title}</p>}
        <p className="leading-relaxed break-words">{message}</p>
      </div>
      {onDismiss && (
        <button
          type="button"
          onClick={onDismiss}
          className="p-0.5 opacity-60 hover:opacity-100 cursor-pointer"
          aria-label={t('common.dismiss')}
        >
          <X className="w-4 h-4" />
        </button>
      )}
    </div>
  );
}
