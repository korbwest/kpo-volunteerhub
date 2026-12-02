import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { api, errorMessage } from "./api";
import { Feedback, Pager, useResource } from "./components";
import type { Page } from "./types";

interface Notification {
  id: number;
  title: string;
  body: string;
  project_id: number;
  created_at: string;
  read_at: string | null;
}
interface NotificationPage extends Page<Notification> {
  unread_count: number;
}

export function Notifications() {
  const [page, setPage] = useState(1);
  const [unreadOnly, setUnreadOnly] = useState(false);
  const [busy, setBusy] = useState<number | null>(null);
  const [actionError, setActionError] = useState("");
  const { data, error, loading, reload } = useResource<NotificationPage>(
    `/my/notifications?page=${page}&unread_only=${unreadOnly}`,
    true,
  );
  useEffect(() => {
    const timer = window.setInterval(reload, 30000);
    return () => window.clearInterval(timer);
  }, [reload]);
  async function markRead(id: number) {
    setBusy(id);
    setActionError("");
    try {
      await api(`/notifications/${id}/read`, { method: "POST" });
      setPage(1);
      reload();
    } catch (err) {
      setActionError(errorMessage(err));
    } finally {
      setBusy(null);
    }
  }
  return (
    <section className="panel notifications" aria-label="Уведомления">
      <div className="notification-heading">
        <h2>Уведомления</h2>
        {data && (
          <span className="muted">Непрочитанных: {data.unread_count}</span>
        )}
        <button
          className="text-button"
          disabled={loading || busy !== null}
          onClick={reload}
        >
          Обновить уведомления
        </button>
      </div>
      <label className="notification-filter">
        <input
          type="checkbox"
          checked={unreadOnly}
          onChange={(event) => {
            setUnreadOnly(event.target.checked);
            setPage(1);
          }}
        />
        Только непрочитанные
      </label>
      <Feedback error={error || actionError} loading={loading} />
      {data &&
        (data.items.length ? (
          data.items.map((item) => (
            <article
              className={`notification-item${item.read_at ? "" : " unread"}`}
              key={item.id}
            >
              <h3>{item.title}</h3>
              <p className="muted">
                {new Date(item.created_at).toLocaleString("ru-RU")} ·{" "}
                {item.read_at ? "Прочитано" : "Новое"}
              </p>
              <p className="prewrap">{item.body}</p>
              <div className="notification-actions">
                <Link to={`/projects/${item.project_id}`}>К проекту</Link>
                {!item.read_at && (
                  <button
                    className="secondary"
                    disabled={busy !== null}
                    onClick={() => markRead(item.id)}
                  >
                    {busy === item.id ? "Сохраняем…" : "Отметить прочитанным"}
                  </button>
                )}
              </div>
            </article>
          ))
        ) : (
          <p className="muted">
            {unreadOnly
              ? "Непрочитанных уведомлений нет"
              : "Уведомлений пока нет"}
          </p>
        ))}
      {data && (
        <Pager
          page={page}
          size={data.page_size}
          total={data.total}
          onChange={setPage}
        />
      )}
    </section>
  );
}
