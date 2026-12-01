import { Feedback, useResource } from "./components";
import type { VolunteerStats } from "./types";

export function VolunteerStatistics() {
  const { data, error, loading } =
    useResource<VolunteerStats>("/my/statistics");
  return (
    <section className="panel volunteer-statistics" aria-label="Мои достижения">
      <h2>Мои достижения</h2>
      <Feedback error={error} loading={loading} />
      {data && (
        <>
          <dl className="statistics-grid">
            <div>
              <dt>Баллы</dt>
              <dd>{data.points}</dd>
            </div>
            <div>
              <dt>Завершено проектов</dt>
              <dd>{data.completed_count}</dd>
            </div>
            <div>
              <dt>Средняя оценка</dt>
              <dd>
                {data.average_rating === null
                  ? "Пока нет оценок"
                  : `${data.average_rating.toLocaleString("ru-RU", { maximumFractionDigits: 2 })} / 10`}
              </dd>
            </div>
            <div>
              <dt>Место в рейтинге</dt>
              <dd>
                {data.rank === null
                  ? "Не присвоено"
                  : `${data.rank} из ${data.rated_volunteers}`}
              </dd>
            </div>
            <div>
              <dt>Грейд · уровень {data.grade} из 5</dt>
              <dd>{data.grade_name}</dd>
            </div>
          </dl>
          <p className="muted">
            Место определяется по средней оценке среди волонтёров с оценками.
            При равной оценке место общее. Отменённые участия не учитываются в
            оценке и грейде.
          </p>
        </>
      )}
    </section>
  );
}
