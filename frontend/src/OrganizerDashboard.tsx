import { Link } from "react-router-dom";
import { Feedback, useResource } from "./components";
import { statuses, type Project } from "./types";

interface Dashboard {
  project_count: number;
  projects_by_status: Record<Project["status"], number>;
  participant_count: number;
  pending_count: number;
  completed_count: number;
  recent_projects: (Pick<Project, "id" | "title" | "status"> & {
    participant_count: number;
    pending_count: number;
  })[];
}

export function OrganizerDashboard() {
  const { data, error, loading, reload } = useResource<Dashboard>(
    "/organizer/dashboard",
  );
  return (
    <section
      className="panel organizer-dashboard"
      aria-label="Статистика организатора"
    >
      <div className="dashboard-heading">
        <h2>Ваши проекты и участники</h2>
        <button className="text-button" disabled={loading} onClick={reload}>
          Обновить статистику
        </button>
      </div>
      <Feedback error={error} loading={loading} />
      {data && (
        <>
          <dl className="statistics-grid">
            <div>
              <dt>Всего проектов</dt>
              <dd>{data.project_count}</dd>
            </div>
            <div>
              <dt>Уникальных участников</dt>
              <dd>{data.participant_count}</dd>
            </div>
            <div>
              <dt>Заявок на рассмотрении</dt>
              <dd>{data.pending_count}</dd>
            </div>
            <div>
              <dt>Завершённых участий</dt>
              <dd>{data.completed_count}</dd>
            </div>
          </dl>
          <details className="dashboard-explanation">
            <summary>Как считаются показатели</summary>
            <p className="muted">
              Участники — волонтёры с одобренным или завершённым участием. Один
              человек в нескольких проектах учитывается один раз. Архивные
              проекты входят в статистику.
            </p>
          </details>
          <div
            className="dashboard-links dashboard-statuses"
            aria-label="Проекты по статусам"
          >
            <Link to="/manage?status=DRAFT">
              Черновики: {data.projects_by_status.DRAFT}
            </Link>
            <Link to="/manage?status=PUBLISHED">
              Опубликовано: {data.projects_by_status.PUBLISHED}
            </Link>
            <Link to="/manage?status=ARCHIVED">
              В архиве: {data.projects_by_status.ARCHIVED}
            </Link>
          </div>
          {data.recent_projects.length ? (
            <details className="dashboard-recent">
              <summary>
                Последние созданные проекты{" "}
                <span className="muted">({data.recent_projects.length})</span>
              </summary>
              <div className="project-list">
                {data.recent_projects.map((project) => (
                  <article className="dashboard-project" key={project.id}>
                    <div>
                      <span className="tag">{statuses[project.status]}</span>
                      <h3>
                        <Link to={`/manage/${project.id}`}>
                          {project.title}
                        </Link>
                      </h3>
                      <p className="muted">
                        Участников: {project.participant_count} · Ожидают
                        решения: {project.pending_count}
                      </p>
                    </div>
                    <Link to={`/manage/${project.id}/applications`}>
                      Заявки проекта
                    </Link>
                  </article>
                ))}
              </div>
            </details>
          ) : (
            <p className="muted">У вас пока нет проектов</p>
          )}
        </>
      )}
      <div className="dashboard-links dashboard-actions">
        <Link className="button" to="/manage/new">
          Создать проект
        </Link>
        <Link to="/manage">Все мои проекты</Link>
        <Link to="/manage/applications">Все заявки</Link>
      </div>
    </section>
  );
}
