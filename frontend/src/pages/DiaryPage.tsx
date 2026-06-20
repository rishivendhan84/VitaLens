import { useState } from 'react';
import { PageWrapper } from '../components/layout/PageWrapper';
import { MeshBackground } from '../components/layout/MeshBackground';
import { GlassCard } from '../components/ui/GlassCard';
import { DayHeader } from '../components/diary/DayHeader';
import { todayIso } from '../lib/dates';
import { MacroTotals } from '../components/diary/MacroTotals';
import { MealCardList } from '../components/diary/MealCardList';
import { useDiaryDay } from '../hooks/useDiary';

/** Route: /diary — date-navigable daily log with macro totals and meals. */
export function DiaryPage() {
  const [date, setDate] = useState<string>(() => todayIso());
  const { data: day, isLoading, isError } = useDiaryDay(date);

  return (
    <PageWrapper>
      <MeshBackground />
      <div className="mx-auto flex max-w-xl flex-col gap-6 p-6">
        <DayHeader date={date} onChange={setDate} />

        {isLoading ? (
          <GlassCard className="text-center">
            <p className="text-gray-600">Loading diary&hellip;</p>
          </GlassCard>
        ) : isError || !day ? (
          <GlassCard className="text-center">
            <p className="text-gray-600">Could not load this day&rsquo;s diary.</p>
          </GlassCard>
        ) : (
          <>
            <MacroTotals
              calories={day.total_calories}
              protein={day.total_protein}
              carbs={day.total_carbs}
              fat={day.total_fat}
            />
            <div>
              <h2 className="mb-3 text-lg font-semibold text-gray-900">
                Meals
              </h2>
              <MealCardList scans={day.scans} />
            </div>
          </>
        )}
      </div>
    </PageWrapper>
  );
}

export default DiaryPage;
