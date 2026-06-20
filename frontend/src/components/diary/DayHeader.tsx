import { motion } from 'framer-motion';
import { dayLabel, shiftIso, todayIso } from '../../lib/dates';

interface DayHeaderProps {
  /** Currently selected date as an ISO string (YYYY-MM-DD). */
  date: string;
  onChange: (date: string) => void;
  className?: string;
}

/** Date navigation header with prev/next controls. Next is disabled in the future. */
export function DayHeader({ date, onChange, className = '' }: DayHeaderProps) {
  const isToday = date >= todayIso();

  return (
    <div className={`flex items-center justify-between gap-4 ${className}`}>
      <motion.button
        type="button"
        whileHover={{ scale: 1.05 }}
        whileTap={{ scale: 0.95 }}
        onClick={() => onChange(shiftIso(date, -1))}
        aria-label="Previous day"
        className="flex h-10 w-10 items-center justify-center rounded-full bg-white/60 text-gray-700 shadow-sm backdrop-blur transition hover:bg-white"
      >
        <span aria-hidden="true">&#8592;</span>
      </motion.button>

      <div className="text-center">
        <h1 className="text-xl font-bold text-gray-900">{dayLabel(date)}</h1>
        <p className="text-sm text-gray-500">{date}</p>
      </div>

      <motion.button
        type="button"
        whileHover={isToday ? undefined : { scale: 1.05 }}
        whileTap={isToday ? undefined : { scale: 0.95 }}
        onClick={() => !isToday && onChange(shiftIso(date, 1))}
        disabled={isToday}
        aria-label="Next day"
        className="flex h-10 w-10 items-center justify-center rounded-full bg-white/60 text-gray-700 shadow-sm backdrop-blur transition hover:bg-white disabled:cursor-not-allowed disabled:opacity-40"
      >
        <span aria-hidden="true">&#8594;</span>
      </motion.button>
    </div>
  );
}
