import { useState } from "react";
import { toast } from "sonner";
import { ArrowRight, Clock3, Film, MoreHorizontal, Plus, Trash2 } from "lucide-react";
import { api, Config, fileUrl, ProjectSummary, STATUS, timeAgo } from "@/api";
import { Kind, KINDS, kindById } from "@/kinds";
import { Button } from "@/components/ui/button";
import { Badge, Segmented } from "@/components/ui/controls";
import { useConfirm } from "@/components/ui/confirm";
import { Menu, MenuContent, MenuItem, MenuTrigger } from "@/components/ui/overlays";

const byUpdated = (a: ProjectSummary, b: ProjectSummary) => b.updated - a.updated;

/** Tạo video mới cho một loại + vài dự án gần đây bên dưới */
export function NewVideoPage({
  kind,
  config,
  projects,
  onOpen,
  onChanged,
  onOpenSettings,
  onShowAll,
}: {
  kind: Kind;
  config: Config | null;
  projects: ProjectSummary[] | null;
  onOpen: (id: string) => void;
  onChanged: () => void;
  onOpenSettings: (tab: "voice" | "claude") => void;
  onShowAll: () => void;
}) {
  const Composer = kind.Composer;
  const recent = projects?.slice().sort(byUpdated).slice(0, 6) ?? null;
  return (
    <div className="min-h-0 flex-1 overflow-y-auto">
      <div className="mx-auto flex max-w-[1240px] flex-col gap-8 px-6 pb-12 pt-6 max-md:px-4">
        <a href="/cartoon" className="flex items-center justify-between gap-4 rounded-lg border border-line bg-panel p-5 hover:border-line-strong">
          <div><h2 className="font-semibold">Cartoon Storytelling V3</h2><p className="mt-1 text-sm text-fg-2">Nhân vật có trang phục, chuyển động tách lớp và thư viện hình ảnh GPT.</p></div><ArrowRight className="size-5 shrink-0" />
        </a>
        <Composer
          key={kind.id}
          config={config}
          onCreated={(id) => {
            onChanged();
            onOpen(id);
          }}
          onOpenSettings={onOpenSettings}
        />

        <section className="rounded-lg border border-line bg-panel">
          <div className="flex h-12 items-center justify-between gap-3 border-b border-line px-5">
            <h2 className="text-sm font-semibold">Dự án gần đây</h2>
            {projects && projects.length > 0 && (
              <Button variant="ghost" size="sm" onClick={onShowAll} className="-mr-2 text-brand hover:text-brand">
                Xem tất cả <span className="font-mono text-2xs text-fg-3">{projects.length}</span>
                <ArrowRight />
              </Button>
            )}
          </div>
          <div className="p-5">
            <ProjectGrid projects={recent} onOpen={onOpen} onChanged={onChanged} />
          </div>
        </section>
      </div>
    </div>
  );
}

/** Thư viện: toàn bộ dự án, lọc theo loại video */
export function ProjectsPage({
  projects,
  onOpen,
  onChanged,
  onNew,
}: {
  projects: ProjectSummary[] | null;
  onOpen: (id: string) => void;
  onChanged: () => void;
  onNew: () => void;
}) {
  const [filter, setFilter] = useState<string>("all");
  const count = (id: string) => projects?.filter((p) => kindById(p.kind).id === id).length ?? 0;
  const list = projects?.filter((p) => filter === "all" || kindById(p.kind).id === filter).sort(byUpdated) ?? null;
  return (
    <div className="min-h-0 flex-1 overflow-y-auto">
      <div className="mx-auto flex max-w-[1240px] flex-col gap-5 px-6 pb-12 pt-6 max-md:px-4">
        <div className="flex flex-wrap items-center justify-between gap-3">
          {/* điện thoại: bộ lọc cuộn ngang thay vì gãy chữ; chỉ một loại video thì không cần lọc */}
          {KINDS.length > 1 ? <div className="max-w-full overflow-x-auto max-md:-mx-4 max-md:px-4">
          <Segmented
            ariaLabel="Lọc theo loại video"
            value={filter}
            onChange={setFilter}
            options={[
              { value: "all", label: <>Tất cả <span className="font-mono text-2xs text-fg-3">{projects?.length ?? 0}</span></> },
              ...KINDS.map((k) => ({
                value: k.id,
                label: (
                  <>
                    <k.icon className="size-3.5" />
                    {k.label} <span className="font-mono text-2xs text-fg-3">{count(k.id)}</span>
                  </>
                ),
              })),
            ]}
          />
          </div> : <h2 className="text-sm font-semibold">Tất cả dự án <span className="font-mono text-2xs text-fg-3">{projects?.length ?? 0}</span></h2>}
          <Button variant="primary" size="sm" onClick={onNew}>
            <Plus /> Video mới
          </Button>
        </div>
        <ProjectGrid projects={list} onOpen={onOpen} onChanged={onChanged} />
      </div>
    </div>
  );
}

function ProjectGrid({ projects, onOpen, onChanged }: { projects: ProjectSummary[] | null; onOpen: (id: string) => void; onChanged: () => void }) {
  if (projects === null)
    return (
      <div className="grid grid-cols-[repeat(auto-fill,minmax(168px,1fr))] gap-4">
        {[0, 1, 2, 3].map((i) => (
          <div key={i} className="aspect-[9/16] animate-pulse rounded-lg bg-raised" />
        ))}
      </div>
    );
  if (projects.length === 0)
    return (
      <div className="flex flex-col items-center gap-2 rounded-lg border border-dashed border-line py-10 text-center">
        <img src="/brand/empty-projects.svg" alt="" className="h-28 opacity-80" />
        <p className="text-sm font-medium">Chưa có dự án nào</p>
        <p className="max-w-sm text-sm text-fg-2">Viết ý tưởng và bấm Viết kịch bản. Dự án sẽ hiện ở đây.</p>
      </div>
    );
  return (
    <ul className="grid grid-cols-[repeat(auto-fill,minmax(168px,1fr))] gap-4">
      {projects.map((p) => (
        <ProjectCard key={p.id} p={p} onOpen={() => onOpen(p.id)} onChanged={onChanged} />
      ))}
    </ul>
  );
}

function ProjectCard({ p, onOpen, onChanged }: { p: ProjectSummary; onOpen: () => void; onChanged: () => void }) {
  const st = STATUS[p.status];
  const confirm = useConfirm();
  const remove = async () => {
    const ok = await confirm({
      title: "Xoá dự án này?",
      description: `“${p.title}” cùng kịch bản và video sẽ bị xoá khỏi máy. Không khôi phục lại được.`,
      confirmLabel: "Xoá dự án",
    });
    if (!ok) return;
    try {
      await api.remove(p.id);
      toast.success("Đã xoá dự án");
      onChanged();
    } catch (e) {
      toast.error("Không xoá được", { description: (e as Error).message });
    }
  };
  return (
    <li className="group flex flex-col overflow-hidden rounded-lg border border-line bg-panel transition-colors hover:border-line-strong">
      <button onClick={onOpen} className="relative aspect-[9/16] overflow-hidden bg-raised" aria-label={`Mở dự án ${p.title}`}>
        {p.thumb ? (
          <img src={fileUrl(p.id, p.thumb, p.thumbs_version ?? 0)} alt="" className="size-full object-cover" loading="lazy" />
        ) : (
          <div className="grid size-full place-items-center bg-paper/95">
            <Film className="size-8 text-ink/30" />
          </div>
        )}
        <span className="absolute left-2 top-2 flex items-center gap-1.5">
          <Badge tone={st.tone} className="bg-sidebar/90">
            {st.label}
          </Badge>
        </span>
        <span className="absolute bottom-2 right-2 flex h-7 items-center gap-1 rounded bg-sidebar/90 px-2 text-xs font-medium text-fg opacity-0 transition-opacity group-hover:opacity-100">
          Mở <ArrowRight className="size-3.5" />
        </span>
      </button>
      <div className="flex items-start justify-between gap-1 border-t border-line px-3 py-2.5">
        <div className="min-w-0">
          <p className="truncate text-sm font-medium" title={p.title}>
            {p.title}
          </p>
          <p className="mt-0.5 flex items-center gap-1.5 text-2xs text-fg-3">
            <Clock3 className="size-3" aria-hidden /> {timeAgo(p.updated)}
            {p.shots > 0 && <span>· <span className="font-mono">{p.shots}</span> cảnh</span>}
          </p>
        </div>
        <Menu>
          <MenuTrigger asChild>
            <Button variant="ghost" size="icon-sm" aria-label="Tuỳ chọn dự án" className="-mr-1.5 size-7 shrink-0">
              <MoreHorizontal />
            </Button>
          </MenuTrigger>
          <MenuContent align="end">
            <MenuItem onSelect={onOpen}>
              <ArrowRight /> Mở dự án
            </MenuItem>
            <MenuItem danger onSelect={remove}>
              <Trash2 /> Xoá dự án
            </MenuItem>
          </MenuContent>
        </Menu>
      </div>
    </li>
  );
}
