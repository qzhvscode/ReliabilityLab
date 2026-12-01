import { useState } from 'react';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api, type AnnotationTarget } from '../../api/client';

export function ChartAnnotations({ page, chart, id }: {
  page: AnnotationTarget['page'];
  chart: AnnotationTarget['chart'];
  id: string;
}) {
  const [open, setOpen] = useState(false);
  const [body, setBody] = useState('');
  const [editing, setEditing] = useState<number | null>(null);
  const target: AnnotationTarget = { page, chart, object_kind: page, object_id: id };
  const key = ['annotations', page, chart, id];
  const client = useQueryClient();
  const notes = useQuery({ queryKey: key, queryFn: () => api.getAnnotations(target), enabled: open, retry: false });
  const mutation = useMutation({
    mutationFn: async (action: 'save' | number) => {
      if (typeof action === 'number') await api.removeAnnotation(action);
      else if (editing != null) await api.changeAnnotation(editing, body.trim());
      else await api.addAnnotation({ ...target, body: body.trim() });
    },
    onSuccess: (_, action) => {
      if (action === 'save' || editing === action) {
        setBody('');
        setEditing(null);
      }
      return client.invalidateQueries({ queryKey: key });
    },
  });

  return (
    <details onToggle={(event) => setOpen(event.currentTarget.open)}>
      <summary>本人批注</summary>
      {notes.error && <p role="alert">{notes.error.message}</p>}
      {mutation.error && <p role="alert">{mutation.error.message}</p>}
      {notes.data?.map((note) => (
        <div key={note.id}>
          <p style={{ whiteSpace: 'pre-wrap' }}>{note.body}</p>
          <button className="btn btn-sm" type="button" disabled={mutation.isPending} onClick={() => {
            setBody(note.body);
            setEditing(note.id);
          }}>编辑</button>
          <button className="btn btn-sm" type="button" disabled={mutation.isPending} onClick={() => mutation.mutate(note.id)}>删除</button>
        </div>
      ))}
      <form onSubmit={(event) => {
        event.preventDefault();
        if (body.trim() && !mutation.isPending) mutation.mutate('save');
      }}>
        <label>批注正文 <textarea value={body} maxLength={10000} onChange={(event) => setBody(event.target.value)} /></label>
        <button className="btn btn-sm" type="submit" disabled={!body.trim() || mutation.isPending}>保存批注</button>
        {editing != null && <button className="btn btn-sm" type="button" onClick={() => {
          setBody('');
          setEditing(null);
        }}>取消编辑</button>}
      </form>
    </details>
  );
}

export function TalkDownload({ target }: { target: Parameters<typeof api.exportTalk>[0] }) {
  const download = useMutation({ mutationFn: () => api.exportTalk(target) });
  return (
    <>
      <button className="btn btn-sm" type="button" disabled={download.isPending} onClick={() => download.mutate()}>导出讲稿</button>
      {download.error && <p role="alert">{download.error.message}</p>}
    </>
  );
}
