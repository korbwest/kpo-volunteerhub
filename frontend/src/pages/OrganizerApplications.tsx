import { useState, type FormEvent } from "react";
import { Link, Navigate, useParams } from "react-router-dom";
import { api, ApiError, errorMessage } from "../api";
import { ApplicationHistory } from "../ApplicationHistory";
import { Avatar } from "../Avatar";
import { Empty, Feedback, Pager, useResource } from "../components";
import { useSession } from "../session";
import {
  applicationStatuses,
  type OrganizerApplication,
  type Page,
} from "../types";

export default function OrganizerApplications() {
  const { id } = useParams();
  const { user, loading } = useSession();
  if (loading) return <Feedback loading />;
  if (!user) return <Navigate to="/login" replace />;
  if (user.role !== "ORGANIZER") return <Navigate to="/" replace />;
  return <ApplicationList key={`${user.id}-${id || "all"}`} projectId={id} />;
}

function DecisionCard({
  application,
  onDecision,
}: {
  application: OrganizerApplication;
  onDecision: (error?: string) => void;
}) {
  const [comment, setComment] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [rating, setRating] = useState("");
  async function decide(status: "APPROVED" | "REJECTED" | "COMPLETED") {
    const completing = status === "COMPLETED";
    if (busy || (completing ? !rating : !comment.trim())) return;
    setBusy(true);
    setError("");
    try {
      await api(
        `/applications/${application.id}/${completing ? "complete" : "decision"}`,
        {
          method: "POST",
          body: JSON.stringify(
            completing
              ? { rating: Number(rating), comment: comment.trim() }
              : { status, comment: comment.trim() },
          ),
        },
      );
      onDecision();
    } catch (err) {
      if (err instanceof ApiError && err.status === 409)
        onDecision(errorMessage(err));
      else setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  }
  return (
    <article className="panel organizer-application">
      <div className="applicant-heading">
        <Avatar
          src={application.volunteer.avatar_url}
          name={application.volunteer.name}
        />
        <div className="applicant-info">
          <h2>
            <Link to={`/volunteers/${application.volunteer.id}`}>
              {application.volunteer.name}
            </Link>
          </h2>
          <p className="muted">
            {application.volunteer.city || "Город не указан"}
          </p>
        </div>
        <strong className="application-status">
          {applicationStatuses[application.status]}
        </strong>
      </div>
      <p>
        Проект:{" "}
        <Link to={`/projects/${application.project_id}`}>
          {application.project.title}
        </Link>
      </p>
      <p className="muted">
        Подана: {new Date(application.created_at).toLocaleString("ru-RU")}
      </p>
      <ApplicationHistory events={application.history} />
      {application.status === "APPROVED" &&
        application.project.status === "PUBLISHED" &&
        (new Date(application.project.starts_at).getTime() <= Date.now() ? (
          <div className="application-decision">
            <div className="completion-fields">
              <label>
                Оценка волонтёру
                <select
                  value={rating}
                  required
                  disabled={busy}
                  onChange={(event) => setRating(event.target.value)}
                >
                  <option value="">Выберите оценку</option>
                  {Array.from({ length: 10 }, (_, index) => index + 1).map(
                    (value) => (
                      <option key={value} value={value}>
                        {value} / 10
                      </option>
                    ),
                  )}
                </select>
              </label>
              <label>
                Комментарий к выполнению (необязательно)
                <textarea
                  rows={2}
                  maxLength={2000}
                  value={comment}
                  disabled={busy}
                  onChange={(event) => setComment(event.target.value)}
                />
              </label>
            </div>
            <p className="muted">
              Подтвердите выполненную работу. Оценка повлияет на рейтинг
              волонтёра; изменить её после сохранения нельзя.
            </p>
            <div className="actions">
              <button
                disabled={busy || !rating}
                onClick={() => decide("COMPLETED")}
              >
                {busy ? "Сохраняем…" : "Подтвердить выполнение"}
              </button>
            </div>
          </div>
        ) : (
          <p className="muted">
            Подтверждение выполнения станет доступно после начала проекта.
          </p>
        ))}
      {application.status === "PENDING" &&
        application.project.status === "PUBLISHED" && (
          <div className="application-decision">
            <label>
              Комментарий к решению
              <textarea
                rows={2}
                maxLength={2000}
                required
                value={comment}
                disabled={busy}
                onChange={(event) => setComment(event.target.value)}
              />
            </label>
            <p className="muted">
              Волонтёр увидит комментарий в истории заявки.
            </p>
            <div className="actions">
              <button
                disabled={busy || !comment.trim()}
                onClick={() => decide("APPROVED")}
              >
                Одобрить
              </button>
              <button
                className="danger"
                disabled={busy || !comment.trim()}
                onClick={() => decide("REJECTED")}
              >
                Отклонить
              </button>
            </div>
            {busy && <p role="status">Сохраняем решение…</p>}
          </div>
        )}
      <Feedback error={error} />
    </article>
  );
}

function ApplicationList({ projectId }: { projectId?: string }) {
  const [page, setPage] = useState(1);
  const [status, setStatus] = useState("");
  const [search, setSearch] = useState("");
  const [actionError, setActionError] = useState("");
  const [saved, setSaved] = useState(false);
  const query = new URLSearchParams({ page: String(page) });
  if (projectId) query.set("project_id", projectId);
  if (status) query.set("status", status);
  if (search) query.set("search", search);
  const { data, error, loading, reload } = useResource<
    Page<OrganizerApplication>
  >(`/organizer/applications?${query}`);
  function find(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSearch(
      String(new FormData(event.currentTarget).get("search") || "").trim(),
    );
    setPage(1);
  }
  function decided(message?: string) {
    setActionError(message || "");
    setSaved(!message);
    setPage(1);
    reload();
  }
  return (
    <>
      <Link
        className="back"
        to={projectId ? `/manage/${projectId}` : "/manage"}
      >
        {projectId ? "К управлению проектом" : "Мои проекты"}
      </Link>
      <h1>{projectId ? "Заявки проекта" : "Заявки волонтёров"}</h1>
      {projectId && (
        <Link to="/manage/applications">Заявки на все мои проекты</Link>
      )}
      <form className="filters panel" onSubmit={find}>
        <label className="grow">
          Поиск
          <input
            name="search"
            maxLength={160}
            placeholder="Имя волонтёра или название проекта"
          />
        </label>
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
        <button>Найти</button>
      </form>
      <Feedback error={error || actionError} loading={loading} />
      {saved && (
        <p className="success" role="status">
          Решение сохранено
        </p>
      )}
      {data && <p className="muted">Найдено заявок: {data.total}</p>}
      {data &&
        (data.items.length ? (
          <div className="organizer-application-list">
            {data.items.map((application) => (
              <DecisionCard
                key={`${application.id}-${application.status}`}
                application={application}
                onDecision={decided}
              />
            ))}
          </div>
        ) : (
          <Empty
            title="Заявки не найдены"
            text="Попробуйте изменить фильтры или дождитесь новых заявок."
          />
        ))}
      {data && (
        <Pager
          page={page}
          total={data.total}
          size={data.page_size}
          onChange={setPage}
        />
      )}
    </>
  );
}
