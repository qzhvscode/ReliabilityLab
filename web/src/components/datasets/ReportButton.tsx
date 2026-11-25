import React, { useState } from 'react';
import { api } from '../../api/client';

export const ReportButton: React.FC<{ name: string }> = ({ name }) => {
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const download = async () => {
    setBusy(true);
    setError(null);
    try {
      const url = URL.createObjectURL(await api.getReport(name));
      const link = document.createElement('a');
      link.href = url;
      link.download = `${name}-report.html`;
      link.click();
      setTimeout(() => URL.revokeObjectURL(url), 10000);
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };
  return (
    <>
      <button type="button" className="btn btn-sm" disabled={busy} onClick={download} title="运行完整流程生成报告，约一分钟">
        {busy ? '正在生成报告，约一分钟...' : '下载完整报告 ↓'}
      </button>
      {error && <span role="alert" style={{ color: 'var(--rubric)' }}>{error}</span>}
    </>
  );
};
