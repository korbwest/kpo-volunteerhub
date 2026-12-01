export interface User {
  id: number;
  email: string;
  name: string;
  role: "VOLUNTEER" | "ORGANIZER";
  organization_name: string | null;
  city: string;
  description: string;
  skills: string;
  interests: string;
  website: string;
  avatar_url: string;
}
export type Organization = Pick<
  User,
  "id" | "organization_name" | "city" | "description" | "website" | "avatar_url"
>;
export interface Project {
  id: number;
  owner_id: number;
  title: string;
  city: string;
  location: string;
  starts_at: string;
  duration: number;
  duration_unit: string;
  description: string;
  category: string;
  cover_url: string;
  status: "DRAFT" | "PUBLISHED" | "ARCHIVED";
}
export interface Page<T> {
  items: T[];
  total: number;
  page: number;
  page_size: number;
}
export type ApplicationStatus =
  | "PENDING"
  | "APPROVED"
  | "REJECTED"
  | "CANCELLED"
  | "COMPLETED";
export interface ApplicationEvent {
  id: number;
  from_status: ApplicationStatus | null;
  to_status: ApplicationStatus;
  points_delta: number;
  rating: number | null;
  comment: string;
  created_at: string;
}
export interface Application {
  id: number;
  project_id: number;
  status: ApplicationStatus;
  created_at: string;
  project: Pick<Project, "id" | "title" | "status" | "starts_at">;
  history: ApplicationEvent[];
}
export interface ApplicationPage extends Page<Application> {
  active_count: number;
  limit: number;
}
export interface VolunteerStats {
  points: number;
  completed_count: number;
  average_rating: number | null;
  rank: number | null;
  rated_volunteers: number;
  grade: number;
  grade_name: string;
}
export interface VolunteerProfile {
  id: number;
  name: string;
  avatar_url: string;
  city: string;
  description: string;
  skills: string;
  interests: string;
}
export interface OrganizerApplication extends Application {
  volunteer: Pick<VolunteerProfile, "id" | "name" | "avatar_url" | "city">;
}
export const applicationStatuses: Record<ApplicationStatus, string> = {
  PENDING: "На рассмотрении",
  APPROVED: "Одобрена",
  REJECTED: "Отклонена",
  CANCELLED: "Отменена",
  COMPLETED: "Участие завершено",
};
export interface Session {
  user: User;
  csrf_token: string;
}
export const categories: Record<string, string> = {
  ANIMALS: "Помощь животным",
  ECOLOGY: "Экология",
  SOCIAL: "Социальная помощь",
  CULTURE: "Культура",
  EDUCATION: "Образование",
};
export const statuses: Record<string, string> = {
  DRAFT: "Черновик",
  PUBLISHED: "Опубликован",
  ARCHIVED: "В архиве",
};
export const units: Record<string, string> = {
  HOURS: "ч.",
  DAYS: "дн.",
  WEEKS: "нед.",
  MONTHS: "мес.",
};
