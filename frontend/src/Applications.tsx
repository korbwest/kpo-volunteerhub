import { useState } from "react";
import { Link } from "react-router-dom";
import { api, errorMessage } from "./api";
import { Empty, Feedback, Pager, useResource } from "./components";
import {
  applicationStatuses,
  type Application,
  type ApplicationPage,
  type Project,
} from "./types";

function ApplicationDetails({
  application,
  onChange,
}: {
  application: Application;
  onChange: () => void;
}) {
  const [confirming, setConfirming] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  async function cancel() {
    setBusy(true);
    setError("");
    try {
      await api(`/applications/${application.id}/cancel`, { method: "POST" });
      setConfirming(false);
      onChange();
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }
  return (
    <div className="application-details">
      <p>
        <strong>{applicationStatuses[application.status]}</strong>
      </p>
      <p className="muted">
        Подана: {new Date(application.created_at).toLocaleString("ru-RU")}
      </p>
      {application.history.length > 0 && (
        <ul className="application-history" aria-label="История заявки">
          {application.history.map((event) => (
            <li key={event.id}>
              {new Date(event.created_at).toLocaleString("ru-RU")} —{" "}
              {applicationStatuses[event.to_status]}
              {event.points_delta < 0 &&
                ` · штраф: ${event.points_delta} балл(ов)`}
            </li>
          ))}
        </ul>
      )}
      {application.status === "CANCELLED" ||
      application.status === "REJECTED" ? (
        <p className="muted">Повторная подача на этот проект недоступна.</p>
      ) : null}
      {application.status !== "CANCELLED" &&
        (confirming ? (
          <div className="notice">
            <p>Отменить заявку? Подать её повторно будет нельзя.</p>
            {application.status === "APPROVED" && (
              <p>
                Штраф до начала проекта — 1 балл, после начала проекта — 5
                баллов.
              </p>
            )}
            {application.status === "COMPLETED" && (
              <p>
                Результат участия будет аннулирован без дополнительного штрафа.
              </p>
            )}
            <div className="actions">
              <button className="danger" disabled={busy} onClick={cancel}>
                {busy ? "Отменяем…" : "Подтвердить отмену"}
              </button>
              <button
                className="secondary"
                disabled={busy}
                onClick={() => setConfirming(false)}
              >
                Оставить заявку
              </button>
            </div>
          </div>
        ) : (
          <button
            className="secondary"
            disabled={busy}
            onClick={() => setConfirming(true)}
          >
            Отменить заявку
          </button>
        ))}
      <Feedback error={error} />
    </div>
  );
}

export function ProjectApplications({ project }: { project: Project }) {
  const { data, error, loading, reload } = useResource<ApplicationPage>(
    `/my/applications?project_id=${project.id}`,
  );
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState("");
  async function submit() {
    setBusy(true);
    setActionError("");
    try {
      await api(`/projects/${project.id}/applications`, { method: "POST" });
    } catch (err) {
      setActionError(errorMessage(err));
    } finally {
      setBusy(false);
      reload();
    }
  }
  const application = data?.items[0];
  const started = new Date(project.starts_at).getTime() <= Date.now();
  return (
    <section aria-label="Заявка на участие">
      <h2>Ваша заявка</h2>
      <Feedback error={error || actionError} loading={loading} />
      {data && (
        <p className="muted">
          Активные заявки: {data.active_count} из {data.limit}
        </p>
      )}
      {application ? (
        <ApplicationDetails
          key={application.id}
          application={application}
          onChange={reload}
        />
      ) : data && !loading ? (
        project.status !== "PUBLISHED" ? (
          <p>Приём заявок закрыт.</p>
        ) : started ? (
          <p>Проект уже начался. Приём заявок закрыт.</p>
        ) : (
          <>
            {data.active_count >= data.limit && (
              <p>
                Достигнут лимит активных заявок. Отмените одну из них, чтобы
                подать новую.
              </p>
            )}
            <button
              disabled={busy || data.active_count >= data.limit}
              onClick={submit}
            >
              {busy ? "Отправляем…" : "Подать заявку"}
            </button>
          </>
        )
      ) : null}
    </section>
  );
}

export function MyApplications() {
  const [page, setPage] = useState(1);
  const [status, setStatus] = useState("");
  const { data, error, loading, reload } = useResource<ApplicationPage>(
    `/my/applications?page=${page}${status ? `&status=${status}` : ""}`,
  );
  return (
    <section className="panel" aria-label="Мои заявки">
      <h2>Мои заявки</h2>
      {data && (
        <p className="muted">
          Активные заявки: {data.active_count} из {data.limit}
        </p>
      )}
      <label>
        Статус заявки
        <select
          value={status}
          onChange={(event) => {
            setStatus(event.target.value);
            setPage(1);
          }}
        >
          <option value="">Все статусы</option>
          {Object.entries(applicationStatuses).map(([value, label]) => (
            <option key={value} value={value}>
              {label}
            </option>
          ))}
        </select>
      </label>
      <Feedback error={error} loading={loading} />
      {data &&
        (data.items.length ? (
          <>
            {data.items.map((application) => (
              <article key={application.id} className="application-item">
                <h3>
                  <Link to={`/projects/${application.project_id}`}>
                    {application.project.title}
                  </Link>
                </h3>
                {application.project.status === "ARCHIVED" && (
                  <span className="tag">В архиве</span>
                )}
                <ApplicationDetails
                  application={application}
                  onChange={() => {
                    setPage(1);
                    reload();
                  }}
                />
              </article>
            ))}
            <Pager
              page={page}
              total={data.total}
              size={data.page_size}
              onChange={setPage}
            />
          </>
        ) : (
          <Empty
            title={
              status ? "Заявок с таким статусом нет" : "У вас пока нет заявок"
            }
            text="Выберите подходящий проект в каталоге."
          />
        ))}
      <Link to="/">Найти проект</Link>
    </section>
  );
}
