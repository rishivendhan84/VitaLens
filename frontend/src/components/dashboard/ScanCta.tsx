import { useNavigate } from 'react-router-dom';
import { GradientButton } from '../ui/GradientButton';

interface ScanCtaProps {
  className?: string;
}

/** Prominent call-to-action that routes the user to the scan flow. */
export function ScanCta({ className = '' }: ScanCtaProps) {
  const navigate = useNavigate();

  return (
    <div className={`flex flex-col items-center gap-3 text-center ${className}`}>
      <GradientButton
        type="button"
        onClick={() => navigate('/scan')}
        className="w-full max-w-xs py-4 text-lg"
      >
        <span className="mr-2" aria-hidden="true">
          &#128247;
        </span>
        Scan a meal
      </GradientButton>
      <p className="text-sm text-gray-500">
        Snap your plate to log macros instantly.
      </p>
    </div>
  );
}
