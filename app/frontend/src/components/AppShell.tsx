import { useEffect, useState } from "react";
import type { LucideIcon } from "lucide-react";
import { FolderOpen, PanelLeftClose, PanelLeftOpen, Settings2 } from "lucide-react";
import type { Config, ProjectSummary } from "@/api";
import { KINDS } from "@/kinds";
import { Tip } from "@/components/ui/overlays";
import { cn } from "@/lib/utils";

/* ---------------- Điều hướng (hash) ---------------- */

/** Mục trong trang Cài đặt (xem SECTIONS trong pages/Settings.tsx); mục lạ thì trang tự về mục đầu */
export type SettingsTab = string;
export type Route =
  | { page: "new"; kind: string }
  | { page: "projects" }
  | { page: "project"; id: string }
  | { page: "settings"; tab: SettingsTab };

export const hrefOf = (r: Route): string =>
  r.page === "project"
    ? `#/p/${r.id}`
    : r.page === "projects"
      ? "#/projects"
      : r.page === "settings"
        ? `#/settings/${r.tab}`
        : r.kind === KINDS[0].id
          ? "#/"
          : `#/new/${r.kind}`;

function readRoute(): Route {
  const h = location.hash;
  let m = h.match(/^#\/p\/([\w-]+)/);
  if (m) return { page: "project", id: m[1] };
  if (/^#\/projects/.test(h)) return { page: "projects" };
  m = h.match(/^#\/settings(?:\/(\w+))?/);
  if (m) return { page: "settings", tab: m[1] ?? "voice" };
  m = h.match(/^#\/new\/([\w-]+)/);
  const kind = KINDS.find((k) => k.id === m?.[1])?.id ?? KINDS[0].id;
  return { page: "new", kind };
}

// Điều hướng bằng hash để Back/Forward của trình duyệt và đường dẫn trực tiếp vẫn dùng được
export function useRoute(): [Route, (r: Route) => void] {
  const [route, setRoute] = useState<Route>(readRoute);
  useEffect(() => {
    const on = () => setRoute(readRoute());
    window.addEventListener("hashchange", on);
    return () => window.removeEventListener("hashchange", on);
  }, []);
  return [route, (r) => (location.hash = hrefOf(r))];
}

/* ---------------- Thanh bên ---------------- */

/**
 * Thu gọn thành dải biểu tượng: tự động khi cửa sổ hẹp — màn hình làm việc (ba cột) cần chỗ nên thu gọn dưới 1600 px
 * (MacBook 13–15"), các trang khác dưới 1280 px. Người dùng bấm để đổi (ghi nhớ riêng cho studio / trang thường).
 */
export function useSidebarCollapsed(studio = false): [boolean, () => void] {
  const query = studio ? "(max-width: 1599px)" : "(max-width: 1279px)";
  const key = studio ? "sidebar-collapsed-studio" : "sidebar-collapsed";
  const [narrow, setNarrow] = useState(() => window.matchMedia(query).matches);
  const read = () => {
    try {
      const v = localStorage.getItem(key);
      return v === null ? null : v === "1";
    } catch {
      return null;
    }
  };
  const [pref, setPref] = useState<boolean | null>(read);
  useEffect(() => {
    const mq = window.matchMedia(query);
    setNarrow(mq.matches);
    setPref(read());
    const on = () => {
      setNarrow(mq.matches);
      setPref(null); // đổi cỡ cửa sổ thì theo cỡ mới
    };
    mq.addEventListener("change", on);
    return () => mq.removeEventListener("change", on);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [query]);
  const collapsed = pref ?? narrow;
  const toggle = () => {
    const next = !collapsed;
    setPref(next);
    try {
      localStorage.setItem(key, next ? "1" : "0");
    } catch {
      /* bỏ qua */
    }
  };
  return [collapsed, toggle];
}

const STATUS_DOT: Record<ProjectSummary["status"], string> = {
  drafting: "bg-brand",
  script: "bg-warn",
  storyboard: "bg-fg-3",
  rendering: "bg-brand",
  done: "bg-ok",
  error: "bg-danger",
};

export function Sidebar({
  route,
  projects,
  collapsed,
  onToggle,
}: {
  route: Route;
  projects: ProjectSummary[] | null;
  collapsed: boolean;
  onToggle: () => void;
}) {
  const recent = (projects ?? []).slice().sort((a, b) => b.updated - a.updated).slice(0, 5);
  return (
    <nav
      aria-label="Điều hướng chính"
      className={cn(
        "flex shrink-0 flex-col border-r border-line bg-sidebar transition-[width] duration-150 max-md:hidden",
        collapsed ? "w-[60px]" : "w-[228px]",
      )}
    >
      <a
        href="#/"
        className={cn("flex h-[52px] shrink-0 items-center gap-2.5", collapsed ? "justify-center" : "px-4")}
        aria-label="Studio video — trang đầu"
      >
        <LogoMark />
        {!collapsed && (
          <span className="flex min-w-0 flex-col leading-tight">
            <span className="truncate text-sm font-semibold text-fg">Studio video</span>
            <span className="font-mono text-2xs text-fg-3">v0.1.0 · cục bộ</span>
          </span>
        )}
      </a>

      <div className="flex min-h-0 flex-1 flex-col gap-4 overflow-y-auto overflow-x-hidden px-2 pb-3 pt-2">
        <NavGroup label="Tạo video" collapsed={collapsed}>
          {KINDS.map((k) => (
            <NavItem
              key={k.id}
              href={hrefOf({ page: "new", kind: k.id })}
              icon={k.icon}
              label={k.label}
              active={route.page === "new" && route.kind === k.id}
              collapsed={collapsed}
            />
          ))}
        </NavGroup>

        <NavGroup label="Thư viện" collapsed={collapsed}>
          <NavItem
            href="#/projects"
            icon={FolderOpen}
            label="Dự án"
            active={route.page === "projects"}
            collapsed={collapsed}
            aside={projects?.length ? String(projects.length) : undefined}
          />
        </NavGroup>

        {!collapsed && recent.length > 0 && (
          <NavGroup label="Gần đây" collapsed={false}>
            {recent.map((p) => {
              const active = route.page === "project" && route.id === p.id;
              return (
                <a
                  key={p.id}
                  href={`#/p/${p.id}`}
                  aria-current={active ? "page" : undefined}
                  title={p.title}
                  className={cn(
                    "flex h-8 items-center gap-2.5 rounded-md px-2.5 text-sm text-fg-2 transition-colors hover:bg-raised/70 hover:text-fg",
                    active && "bg-raised font-medium text-fg",
                  )}
                >
                  <span className={cn("size-1.5 shrink-0 rounded-full", STATUS_DOT[p.status])} aria-hidden />
                  <span className="truncate">{p.title || "Chưa đặt tên"}</span>
                </a>
              );
            })}
          </NavGroup>
        )}
      </div>

      <div className="flex shrink-0 flex-col gap-0.5 border-t border-line px-2 py-2">
        <NavItem
          href="#/settings/voice"
          icon={Settings2}
          label="Cài đặt"
          active={route.page === "settings"}
          collapsed={collapsed}
        />
        <NavButton
          icon={collapsed ? PanelLeftOpen : PanelLeftClose}
          label={collapsed ? "Mở rộng thanh bên" : "Thu gọn"}
          collapsed={collapsed}
          onClick={onToggle}
        />
      </div>
    </nav>
  );
}

/** Dấu hiệu app (hình bút chì) trên ô vuông xanh */
function LogoMark() {
  return (
    <span className="grid size-8 shrink-0 place-items-center rounded-md bg-brand-deep">
      <svg viewBox="0 0 64 64" className="size-6" aria-hidden>
        <path fill="#fff" d="M10 11.31Q10 8.31 12.7 9.63L37 21.5l-3.5 5.25L37 32l-3.5 5.25L37 42.5 12.7 54.37Q10 55.69 10 52.69Z" />
        <path fill="rgb(255 255 255 / .72)" d="M10 24.5h25l-1.5 2.25L37 32l-3.5 5.25L35 39.5H10Z" />
        <path fill="rgb(255 255 255 / .9)" d="M37 21.5L49.5 27.6V36.4L37 42.5l-3.5-5.25L37 32l-3.5-5.25Z" />
        <path fill="rgb(255 255 255 / .9)" d="M51.1 28.39L57.03 31.28A.8 .8 0 0 1 57.03 32.72L51.1 35.61Z" />
      </svg>
    </span>
  );
}

function NavGroup({ label, collapsed, children }: { label: string; collapsed: boolean; children: React.ReactNode }) {
  return (
    <div className="flex flex-col gap-0.5">
      {collapsed ? (
        <div className="mx-2 mb-1 h-px bg-line first:hidden" aria-hidden />
      ) : (
        <p className="px-2.5 pb-1 text-2xs text-fg-3">{label}</p>
      )}
      {children}
    </div>
  );
}

const itemCls = (active: boolean, collapsed: boolean) =>
  cn(
    "flex h-9 items-center gap-3 rounded-md text-sm text-fg-2 transition-colors hover:bg-raised/70 hover:text-fg [&_svg]:size-[17px] [&_svg]:shrink-0",
    collapsed ? "w-10 justify-center self-center" : "px-2.5",
    active && "bg-raised font-medium text-fg hover:bg-raised",
  );

function NavItem({
  href,
  icon: Icon,
  label,
  active,
  collapsed,
  aside,
}: {
  href: string;
  icon: LucideIcon;
  label: string;
  active: boolean;
  collapsed: boolean;
  aside?: string;
}) {
  const link = (
    <a href={href} aria-current={active ? "page" : undefined} aria-label={collapsed ? label : undefined} className={itemCls(active, collapsed)}>
      <Icon strokeWidth={1.75} />
      {!collapsed && <span className="flex-1 truncate">{label}</span>}
      {!collapsed && aside && <span className="font-mono text-2xs text-fg-3">{aside}</span>}
    </a>
  );
  return collapsed ? (
    <Tip label={label} side="right">
      {link}
    </Tip>
  ) : (
    link
  );
}

function NavButton({ icon: Icon, label, collapsed, onClick }: { icon: LucideIcon; label: string; collapsed: boolean; onClick: () => void }) {
  const btn = (
    <button type="button" onClick={onClick} aria-label={label} className={itemCls(false, collapsed)}>
      <Icon strokeWidth={1.75} />
      {!collapsed && <span className="flex-1 truncate text-left">{label}</span>}
    </button>
  );
  return collapsed ? (
    <Tip label={label} side="right">
      {btn}
    </Tip>
  ) : (
    btn
  );
}

/**
 * Điện thoại (< 768 px): thanh bên nhường chỗ cho thanh điều hướng ở đáy — đúng 5 mục, nút cao 56 px dễ bấm.
 * Màn hình làm việc tự có nút "Dự án" để quay lại nên không hiện thanh này.
 */
export function MobileNav({ route }: { route: Route }) {
  const items: { href: string; icon: LucideIcon; label: string; active: boolean }[] = [
    ...KINDS.map((k) => ({ href: hrefOf({ page: "new", kind: k.id }), icon: k.icon, label: k.label, active: route.page === "new" && route.kind === k.id })),
    { href: "#/projects", icon: FolderOpen, label: "Dự án", active: route.page === "projects" },
    { href: "#/settings/voice", icon: Settings2, label: "Cài đặt", active: route.page === "settings" },
  ];
  return (
    <nav aria-label="Điều hướng chính" className="flex shrink-0 border-t border-line bg-sidebar pb-[env(safe-area-inset-bottom)] md:hidden">
      {items.map(({ href, icon: Icon, label, active }) => (
        <a
          key={href}
          href={href}
          aria-current={active ? "page" : undefined}
          className={cn(
            "flex h-14 min-w-0 flex-1 flex-col items-center justify-center gap-1 text-2xs text-fg-3 transition-colors",
            active ? "text-fg" : "hover:text-fg-2",
          )}
        >
          <Icon className={cn("size-5", active && "text-brand")} strokeWidth={1.75} />
          <span className="max-w-full truncate px-1">{label}</span>
        </a>
      ))}
    </nav>
  );
}

/* ---------------- Thanh trên ---------------- */

export function TopBar({ title, children }: { title: React.ReactNode; children?: React.ReactNode }) {
  return (
    <header className="flex h-[52px] shrink-0 items-center gap-4 border-b border-line bg-bg px-6 max-md:px-4">
      <span className="md:hidden">
        <LogoMark />
      </span>
      <h1 className="min-w-0 truncate text-md font-semibold">{title}</h1>
      <div className="ml-auto flex items-center gap-1">{children}</div>
    </header>
  );
}

type Tone = "ok" | "warn" | "danger" | "muted";
const DOT: Record<Tone, string> = { ok: "bg-ok", warn: "bg-warn", danger: "bg-danger", muted: "bg-fg-3" };

/** Viên trạng thái: chấm màu + nhãn, bấm được nếu có hành động */
export function StatusPill({ tone, label, detail, title, href }: { tone: Tone; label: string; detail?: string; title?: string; href?: string }) {
  const body = (
    <>
      <span className={cn("size-2 shrink-0 rounded-full", DOT[tone])} aria-hidden />
      <span className="text-fg">{label}</span>
      {detail && <span className="text-xs text-fg-3">{detail}</span>}
    </>
  );
  const cls = "flex h-8 items-center gap-2 rounded-md px-2.5 text-sm whitespace-nowrap";
  return href ? (
    <a href={href} title={title} className={cn(cls, "transition-colors hover:bg-raised")}>
      {body}
    </a>
  ) : (
    <span title={title} className={cls}>
      {body}
    </span>
  );
}

/** Các viên trạng thái dùng dữ liệu app đã có: kết nối máy chủ, Claude, giọng đọc mặc định */
export function SystemStatus({ config, serverOk }: { config: Config | null; serverOk: boolean | null }) {
  const claude = config?.claude;
  const via =
    claude &&
    (claude.provider === "api"
      ? claude.available.includes("api") ? "API" : null
      : claude.provider === "cli"
        ? claude.available.includes("cli") ? "Claude Code" : null
        : claude.available.includes("api")
          ? "API"
          : claude.available.includes("cli")
            ? "Claude Code"
            : null);
  const tts = config?.tts;
  const voice = tts?.providers.find((p) => p.id === tts.default.provider);
  return (
    <div className="flex items-center gap-1 max-lg:hidden">
      <StatusPill
        tone={serverOk === null ? "muted" : serverOk ? "ok" : "danger"}
        label={serverOk === false ? "Mất kết nối" : "Máy chủ"}
        title={serverOk === false ? "Không gọi được máy chủ của app. Kiểm tra cửa sổ dòng lệnh còn chạy không." : "Máy chủ cục bộ đang chạy"}
      />
      {claude && (
        <StatusPill
          tone={via ? "ok" : "warn"}
          label="Claude"
          detail={via ?? "chưa kết nối"}
          title="Cách gọi Claude để viết kịch bản"
          href="#/settings/claude"
        />
      )}
      {voice && (
        <StatusPill
          tone={voice.configured ? "ok" : "warn"}
          label="Giọng đọc"
          detail={voice.name}
          title="Nhà cung cấp giọng đọc mặc định"
          href="#/settings/voice"
        />
      )}
    </div>
  );
}
