import { applicationStatuses, type ApplicationEvent } from "./types";

export function ApplicationHistory({ events }: { events: ApplicationEvent[] }) {
  if (!events.length) return null;
  return (
    <ul className="application-history" aria-label="История заявки">
      {events.map((event) => (
        <li key={event.id}>
          {new Date(event.created_at).toLocaleString("ru-RU")} —{" "}
          {applicationStatuses[event.to_status]}
          {event.points_delta > 0 &&
            ` · начислено: +${event.points_delta} балл(ов)`}
          {event.points_delta < 0 &&
            ` · ${event.from_status === "COMPLETED" ? "аннулирована награда" : "штраф"}: ${event.points_delta} балл(ов)`}
          {event.rating != null && ` · оценка: ${event.rating} / 10`}
          {event.comment && <p className="prewrap">{event.comment}</p>}
        </li>
      ))}
    </ul>
  );
}
