const WORKSPACE_ADMIN_ROLES = new Set(["owner", "admin"]);
const PROJECT_MANAGE_ROLES = new Set(["project_owner", "project_admin"]);
const PROJECT_WRITE_ROLES = new Set(["project_owner", "project_admin", "editor"]);

export function isWorkspaceAdmin(role: string | null | undefined): boolean {
  return role != null && WORKSPACE_ADMIN_ROLES.has(role);
}

export function canManageProjectMembers(role: string | null | undefined): boolean {
  return role === "project_owner" || (role != null && PROJECT_MANAGE_ROLES.has(role));
}

export function canWriteProject(role: string | null | undefined): boolean {
  return role != null && PROJECT_WRITE_ROLES.has(role);
}

export const PROJECT_ROLE_LABELS: Record<string, string> = {
  project_owner: "项目负责人",
  project_admin: "项目管理员",
  editor: "编辑者",
  viewer: "查看者",
};

export const WORKSPACE_ROLE_LABELS: Record<string, string> = {
  owner: "所有者",
  admin: "管理员",
  member: "成员",
  guest: "访客",
};

export const MEMBER_ROLE_OPTIONS = [
  { value: "project_admin", label: "项目管理员" },
  { value: "editor", label: "编辑者" },
  { value: "viewer", label: "查看者" },
];
