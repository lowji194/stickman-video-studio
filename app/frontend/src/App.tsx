import { useCallback, useEffect, useState } from "react";
import { api, Config, ProjectSummary } from "@/api";
import { kindById } from "@/kinds";
import { MobileNav, Sidebar, SystemStatus, TopBar, useRoute, useSidebarCollapsed } from "@/components/AppShell";
import { NewVideoPage, ProjectsPage } from "@/pages/Home";
import SettingsPage from "@/pages/Settings";

export default function App() {
  const [route, go] = useRoute();
  const [projects, setProjects] = useState<ProjectSummary[] | null>(null);
  const [config, setConfig] = useState<Config | null>(null);
  const [serverOk, setServerOk] = useState<boolean | null>(null);
  const [collapsed, toggleSidebar] = useSidebarCollapsed(route.page === "project");

  const refresh = useCallback(() => {
    api
      .projects()
      .then((p) => {
        setProjects(p);
        setServerOk(true);
      })
      .catch(() => {
        setProjects((prev) => prev ?? []);
        setServerOk(false);
      });
  }, []);

  useEffect(() => {
    refresh();
    api.config().then(setConfig).catch(() => {});
    const t = setInterval(refresh, 5000);
    return () => clearInterval(t);
  }, [refresh]);

  const openSettings = (tab: "voice" | "claude" = "voice") => go({ page: "settings", tab });
  const status = <SystemStatus config={config} serverOk={serverOk} />;

  let content: React.ReactNode;
  if (route.page === "project") {
    // màn hình làm việc tự có thanh trên (tên video, trạng thái, nút dựng)
    content = (
      <ProjectPage
        key={route.id}
        id={route.id}
        config={config}
        onChange={refresh}
        onHome={() => go({ page: "projects" })}
        onOpenSettings={() => openSettings("voice")}
      />
    );
  } else if (route.page === "settings") {
    content = (
      <>
        <TopBar title="Cài đặt">{status}</TopBar>
        <SettingsPage tab={route.tab} onTab={(tab) => go({ page: "settings", tab })} config={config} onSaved={setConfig} />
      </>
    );
  } else if (route.page === "projects") {
    content = (
      <>
        <TopBar title="Dự án">{status}</TopBar>
        <ProjectsPage projects={projects} onOpen={(id) => go({ page: "project", id })} onChanged={refresh} onNew={() => go({ page: "new", kind: "handdrawn" })} />
      </>
    );
  } else {
    const kind = kindById(route.kind);
    content = (
      <>
        <TopBar title={`Video mới · ${kind.label}`}>{status}</TopBar>
        <NewVideoPage
          kind={kind}
          config={config}
          projects={projects}
          onOpen={(id) => go({ page: "project", id })}
          onChanged={refresh}
          onOpenSettings={openSettings}
          onShowAll={() => go({ page: "projects" })}
        />
      </>
    );
  }

  return (
    <div className="flex h-full max-md:flex-col">
      <Sidebar route={route} projects={projects} collapsed={collapsed} onToggle={toggleSidebar} />
      <main className="flex min-h-0 min-w-0 flex-1 flex-col bg-bg">{content}</main>
      {route.page !== "project" && <MobileNav route={route} />}
    </div>
  );
}

/** Màn hình làm việc theo loại video của dự án (đọc "kind" từ máy chủ). */
function ProjectPage(props: React.ComponentProps<ReturnType<typeof kindById>["Studio"]>) {
  const [kind, setKind] = useState<string | null>(null);
  useEffect(() => {
    api
      .project(props.id)
      .then((p) => setKind(p.kind ?? null))
      .catch(() => setKind(null))
      .finally(() => setKind((k) => k ?? ""));
  }, [props.id]);
  if (kind === null) return null;
  const Studio = kindById(kind).Studio;
  return (
    <div className="min-h-0 flex-1">
      <Studio {...props} />
    </div>
  );
}
