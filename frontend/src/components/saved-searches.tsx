import { useState } from "react";
import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { toast } from "sonner";
import { Bookmark, Check, Trash2 } from "lucide-react";
import { api, ApiError, useSettings, type SavedSearch } from "@/lib/api";
import { Button, Input, Select } from "@/components/kit";
import { useConfirm } from "@/components/confirm-dialog";

/** Named filter sets for a page: pick one to apply it, or save the current filters. */
export function SavedSearches({
  page,
  params,
  onApply,
}: {
  page: "jobs" | "hunt";
  params: Record<string, unknown>;
  onApply: (params: Record<string, unknown>) => void;
}) {
  const { baseUrl } = useSettings();
  const qc = useQueryClient();
  const confirm = useConfirm();
  const [naming, setNaming] = useState(false);
  const [name, setName] = useState("");
  const [selected, setSelected] = useState("");
  const key = ["saved-searches", baseUrl, page];
  const list = useQuery({
    queryKey: key,
    queryFn: () => api<{ items: SavedSearch[] }>("/api/v1/saved-searches", { query: { page } }),
  });
  const err = (e: unknown) => toast.error(e instanceof ApiError ? e.message : String(e));
  const save = useMutation({
    mutationFn: () =>
      api<SavedSearch>("/api/v1/saved-searches", {
        method: "PUT",
        body: { page, name: name.trim(), params },
      }),
    onSuccess: (s) => {
      toast.success(`Saved “${s.name}”`);
      setNaming(false);
      setName("");
      setSelected(String(s.id));
      qc.invalidateQueries({ queryKey: key });
    },
    onError: err,
  });
  const remove = useMutation({
    mutationFn: (id: string) => api(`/api/v1/saved-searches/${id}`, { method: "DELETE" }),
    onSuccess: () => {
      setSelected("");
      qc.invalidateQueries({ queryKey: key });
    },
    onError: err,
  });
  const items = list.data?.items ?? [];

  return (
    <div className="flex flex-wrap items-center gap-2">
      <Select
        aria-label="Saved searches"
        className="w-48"
        value={selected}
        onChange={(e) => {
          setSelected(e.target.value);
          const found = items.find((s) => String(s.id) === e.target.value);
          if (found) onApply(found.params);
        }}
      >
        <option value="">Saved searches{items.length ? ` (${items.length})` : ""}</option>
        {items.map((s) => (
          <option key={s.id} value={s.id}>
            {s.name}
          </option>
        ))}
      </Select>
      {selected && (
        <Button
          size="icon"
          variant="ghost"
          aria-label="Delete saved search"
          disabled={remove.isPending}
          onClick={async () => {
            const name = items.find((s) => String(s.id) === selected)?.name ?? "this search";
            const ok = await confirm({
              title: "Delete saved search?",
              description: `“${name}” will be removed. Your jobs are not affected.`,
              confirmLabel: "Delete",
              tone: "danger",
            });
            if (ok) remove.mutate(selected);
          }}
        >
          <Trash2 />
        </Button>
      )}
      {naming ? (
        <form
          className="flex items-center gap-2"
          onSubmit={(e) => {
            e.preventDefault();
            if (name.trim()) save.mutate();
          }}
        >
          <Input
            autoFocus
            className="w-44"
            placeholder="Name this search"
            aria-label="Search name"
            maxLength={100}
            value={name}
            onChange={(e) => setName(e.target.value)}
          />
          <Button
            type="submit"
            size="icon"
            aria-label="Save"
            disabled={!name.trim() || save.isPending}
          >
            <Check />
          </Button>
        </form>
      ) : (
        <Button onClick={() => setNaming(true)}>
          <Bookmark />
          Save this search
        </Button>
      )}
    </div>
  );
}
