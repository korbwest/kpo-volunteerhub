import { Link, Navigate, useParams } from "react-router-dom";
import { Avatar } from "../Avatar";
import { Feedback, useResource } from "../components";
import { useSession } from "../session";
import type { VolunteerProfile as Volunteer } from "../types";

export default function VolunteerProfile() {
  const { id } = useParams();
  const { user, loading } = useSession();
  if (loading) return <Feedback loading />;
  if (!user) return <Navigate to="/login" replace />;
  if (user.role !== "ORGANIZER") return <Navigate to="/" replace />;
  return <ProfileDetails key={`${user.id}-${id}`} id={id!} />;
}

function ProfileDetails({ id }: { id: string }) {
  const { data, error, loading } = useResource<Volunteer>(`/volunteers/${id}`);
  return (
    <>
      <Link className="back" to="/manage/applications">
        К заявкам волонтёров
      </Link>
      <Feedback error={error} loading={loading} />
      {data && (
        <section className="panel">
          <Avatar src={data.avatar_url} name={data.name} />
          <p className="eyebrow">ПРОФИЛЬ ВОЛОНТЁРА</p>
          <h1>{data.name}</h1>
          <p className="muted">{data.city || "Город не указан"}</p>
          <h2>О себе</h2>
          <p className="prewrap">
            {data.description || "Описание пока не добавлено."}
          </p>
          <h2>Навыки</h2>
          <p className="prewrap">{data.skills || "Навыки не указаны."}</p>
          <h2>Интересы</h2>
          <p className="prewrap">{data.interests || "Интересы не указаны."}</p>
        </section>
      )}
    </>
  );
}
