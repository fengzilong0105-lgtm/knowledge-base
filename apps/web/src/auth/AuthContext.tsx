import {

  createContext,

  useCallback,

  useContext,

  useEffect,

  useMemo,

  useState,

  type ReactNode,

} from "react";

import { useNavigate } from "react-router-dom";

import {

  ApiError,

  fetchMe,

  login as apiLogin,

  logout as apiLogout,

  register as apiRegister,

  setUnauthorizedHandler,

  switchWorkspace as apiSwitchWorkspace,

  type ProjectSummary,

  type TokenResponse,

  type UserMe,

} from "../api/client";

import { canManageProjectMembers, canWriteProject, isWorkspaceAdmin } from "./roles";

import {

  getStoredProjectId,

  getStoredTokens,

  getStoredWorkspaceId,

  setStoredProjectId,

  setStoredTokens,

  setStoredWorkspaceId,

} from "./storage";



interface AuthContextValue {

  user: UserMe | null;

  loading: boolean;

  currentProjectId: number | null;

  currentProject: ProjectSummary | null;

  setCurrentProjectId: (projectId: number) => void;

  writableProjects: ProjectSummary[];

  isWorkspaceAdmin: boolean;

  canManageMembers: boolean;

  switchingWorkspace: boolean;

  login: (email: string, password: string) => Promise<void>;

  register: (email: string, password: string, displayName: string) => Promise<void>;

  logout: () => Promise<void>;

  refreshUser: () => Promise<UserMe>;

  switchWorkspace: (workspaceId: number) => Promise<void>;

}



const AuthContext = createContext<AuthContextValue | null>(null);



function pickDefaultProject(projects: ProjectSummary[], storedId: number | null): number | null {

  if (!projects.length) return null;

  if (storedId != null && projects.some((p) => p.id === storedId)) {

    return storedId;

  }

  const personal = projects.find((p) => p.slug === "personal" || p.slug === "main");

  return personal?.id ?? projects[0].id;

}



function persistTokens(tokens: TokenResponse): void {

  setStoredTokens({

    access_token: tokens.access_token,

    refresh_token: tokens.refresh_token,

  });

}



function applyUserState(

  me: UserMe,

  setUser: (user: UserMe) => void,

  setCurrentProjectIdState: (id: number | null) => void,

): void {

  setUser(me);

  if (me.workspace_id != null) {

    setStoredWorkspaceId(me.workspace_id);

  }

  const nextProjectId = pickDefaultProject(me.projects, getStoredProjectId());

  setCurrentProjectIdState(nextProjectId);

  if (nextProjectId != null) {

    setStoredProjectId(nextProjectId);

  } else {

    setStoredProjectId(null);

  }

}



export function AuthProvider({ children }: { children: ReactNode }) {

  const navigate = useNavigate();

  const [user, setUser] = useState<UserMe | null>(null);

  const [loading, setLoading] = useState(true);

  const [switchingWorkspace, setSwitchingWorkspace] = useState(false);

  const [currentProjectId, setCurrentProjectIdState] = useState<number | null>(getStoredProjectId());



  const refreshUser = useCallback(async () => {

    let me = await fetchMe();



    const storedWorkspaceId = getStoredWorkspaceId();

    const canRestoreWorkspace =

      storedWorkspaceId != null &&

      me.auth_enabled &&

      !me.auth_bypass &&

      storedWorkspaceId !== me.workspace_id &&

      me.workspaces.some((workspace) => workspace.id === storedWorkspaceId);



    if (canRestoreWorkspace) {

      const tokens = await apiSwitchWorkspace(storedWorkspaceId);

      persistTokens(tokens);

      me = await fetchMe();

    }



    applyUserState(me, setUser, setCurrentProjectIdState);

    return me;

  }, []);



  const setCurrentProjectId = useCallback((projectId: number) => {

    setCurrentProjectIdState(projectId);

    setStoredProjectId(projectId);

  }, []);



  const switchWorkspace = useCallback(

    async (workspaceId: number) => {

      if (user?.workspace_id === workspaceId) {

        return;

      }

      setSwitchingWorkspace(true);

      try {

        const tokens = await apiSwitchWorkspace(workspaceId);

        persistTokens(tokens);

        setStoredWorkspaceId(workspaceId);

        setStoredProjectId(null);

        const me = await fetchMe();

        applyUserState(me, setUser, setCurrentProjectIdState);

      } finally {

        setSwitchingWorkspace(false);

      }

    },

    [user?.workspace_id],

  );



  useEffect(() => {

    setUnauthorizedHandler(() => {

      setStoredTokens(null);

      setUser(null);

      navigate("/login", { replace: true });

    });

    return () => setUnauthorizedHandler(null);

  }, [navigate]);



  useEffect(() => {

    void (async () => {

      try {

        await refreshUser();

      } catch (err) {

        if (!(err instanceof ApiError) || err.status !== 401) {

          console.error(err);

        }

        setUser(null);

      } finally {

        setLoading(false);

      }

    })();

  }, [refreshUser]);



  const login = useCallback(

    async (email: string, password: string) => {

      const tokens = await apiLogin({ email, password });

      persistTokens(tokens);

      await refreshUser();

      navigate("/", { replace: true });

    },

    [navigate, refreshUser],

  );



  const register = useCallback(

    async (email: string, password: string, displayName: string) => {

      const tokens = await apiRegister({ email, password, display_name: displayName });

      persistTokens(tokens);

      await refreshUser();

      navigate("/", { replace: true });

    },

    [navigate, refreshUser],

  );



  const logout = useCallback(async () => {

    const tokens = getStoredTokens();

    try {

      if (tokens?.refresh_token) {

        await apiLogout(tokens.refresh_token);

      }

    } catch {

      // ignore logout errors

    }

    setStoredTokens(null);

    setStoredWorkspaceId(null);

    setStoredProjectId(null);

    setUser(null);

    navigate("/login", { replace: true });

  }, [navigate]);



  const currentProject = useMemo(

    () => user?.projects.find((p) => p.id === currentProjectId) ?? null,

    [user, currentProjectId],

  );



  const writableProjects = useMemo(

    () => (user?.projects ?? []).filter((p) => canWriteProject(p.role)),

    [user],

  );



  const value = useMemo<AuthContextValue>(

    () => ({

      user,

      loading,

      currentProjectId,

      currentProject,

      setCurrentProjectId,

      writableProjects,

      isWorkspaceAdmin: isWorkspaceAdmin(user?.workspace_role),

      canManageMembers: canManageProjectMembers(currentProject?.role),

      switchingWorkspace,

      login,

      register,

      logout,

      refreshUser,

      switchWorkspace,

    }),

    [

      user,

      loading,

      currentProjectId,

      currentProject,

      setCurrentProjectId,

      writableProjects,

      switchingWorkspace,

      login,

      register,

      logout,

      refreshUser,

      switchWorkspace,

    ],

  );



  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>;

}



export function useAuth(): AuthContextValue {

  const ctx = useContext(AuthContext);

  if (!ctx) {

    throw new Error("useAuth must be used within AuthProvider");

  }

  return ctx;

}



export function useRequireAuth(): { loading: boolean; allowed: boolean } {

  const { user, loading } = useAuth();

  if (loading) {

    return { loading: true, allowed: false };

  }

  if (!user) {

    return { loading: false, allowed: false };

  }

  if (user.auth_enabled && !user.auth_bypass && !getStoredTokens()?.access_token) {

    return { loading: false, allowed: false };

  }

  return { loading: false, allowed: true };

}


