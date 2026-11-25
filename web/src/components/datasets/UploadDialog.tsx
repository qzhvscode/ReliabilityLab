/**
 * 上传数据集对话框
 * 支持 CSV 文件选择、口径、单位与可选观测截止时间输入
 * 精确回显 409、413、422 等后端返回的具体原因
 */

import React, { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { api, type ApiError } from '../../api/client';
import type { UploadPreview } from '../../types/api';
import { FindingList } from '../common/Findings';

type Kind = 'interfailure_times' | 'failure_times' | 'grouped_counts';
const KIND_LABELS: Record<Kind, string> = {
  interfailure_times: '失效间隔',
  failure_times: '累计失效时刻',
  grouped_counts: '分组失效计数',
};
const CONFIDENCE: Record<string, string> = { low: '把握低', medium: '把握中等', high: '把握高' };
// 仅示意格式的示例数值，不是真实失效记录
const TEMPLATES: Record<Kind, string> = {
  interfailure_times: 'interval\n12.5\n8\n30.2\n17\n',
  failure_times: 'time\n12.5\n20.5\n50.7\n67.7\n',
  grouped_counts: 'count\n4\n3\n0\n2\n',
};
const downloadTemplate = (kind: Kind) => {
  const url = URL.createObjectURL(new Blob([TEMPLATES[kind]], { type: 'text/csv' }));
  const link = document.createElement('a');
  link.href = url;
  link.download = `template_${kind}.csv`;
  link.click();
  URL.revokeObjectURL(url);
};

interface UploadDialogProps {
  isOpen: boolean;
  onClose: () => void;
  onSuccess?: (datasetName: string) => void;
}

export const UploadDialog: React.FC<UploadDialogProps> = ({ isOpen, onClose, onSuccess }) => {
  const navigate = useNavigate();
  const [file, setFile] = useState<File | null>(null);
  const [name, setName] = useState('');
  const [dataKind, setDataKind] = useState<Kind>('interfailure_times');
  const [unit, setUnit] = useState('seconds');
  const [endTime, setEndTime] = useState<string>('');
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);
  const [column, setColumn] = useState<number | null>(null);
  const [preview, setPreview] = useState<UploadPreview | null>(null);
  const [previewError, setPreviewError] = useState<string | null>(null);
  const [kindTouched, setKindTouched] = useState(false);

  // 选好文件或列之后请后端预览；预览不保存任何内容
  useEffect(() => {
    if (!file) return;
    let stale = false;
    const form = new FormData();
    form.append('file', file);
    if (column != null) form.append('column', String(column));
    form.append('unit', unit.trim());
    const timer = setTimeout(() => {
      api
        .previewDataset(form)
        .then((res) => {
          if (stale) return;
          setPreview(res);
          setPreviewError(null);
        })
        .catch((err: Error) => {
          if (stale) return;
          setPreview(null);
          setPreviewError(err.message);
        });
    }, 300);
    return () => {
      stale = true;
      clearTimeout(timer);
    };
  }, [file, column, unit]);

  const suggested = preview?.suggested_kind as Kind | null | undefined;
  useEffect(() => {
    if (suggested && !kindTouched) setDataKind(suggested);
  }, [suggested, kindTouched]);
  const check = preview?.kinds.find((k) => k.data_kind === dataKind);
  const alerts = check?.findings.filter((f) => f.level !== 'info') ?? [];

  if (!isOpen) return null;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMessage(null);

    if (!file) {
      setErrorMessage('请选择需要上传的 CSV 数据文件');
      return;
    }

    if (preview && preview.columns.length > 1 && column == null) {
      setErrorMessage('文件有多列，请选择要使用的列');
      return;
    }

    if (!name.trim()) {
      setErrorMessage('请输入数据集名称');
      return;
    }

    if (!name.match(/^[a-z0-9_-]{1,40}$/)) {
      setErrorMessage('名称仅允许小写英文字母、数字、下划线及短横线，长度 1-40');
      return;
    }

    try {
      setIsSubmitting(true);
      const formData = new FormData();
      formData.append('file', file);
      formData.append('name', name.trim());
      formData.append('data_kind', dataKind);
      formData.append('unit', unit.trim());
      if (column != null) formData.append('column', String(column));
      if (dataKind === 'failure_times' && endTime.trim()) {
        formData.append('end_time', endTime.trim());
      }

      const res = await api.uploadDataset(formData);
      setIsSubmitting(false);
      onClose();
      if (onSuccess) {
        onSuccess(res.name);
      }
      navigate(`/datasets/${encodeURIComponent(res.name)}`);
    } catch (err: unknown) {
      setIsSubmitting(false);
      const apiErr = err as ApiError;
      if (apiErr.code === 'duplicate_name') {
        setErrorMessage(`名称重复：${apiErr.message}，请更换一个唯一的数据集名称。`);
      } else if (apiErr.code === 'file_too_large' || apiErr.code === 'too_many_rows') {
        setErrorMessage(`文件超限：${apiErr.message}（单文件限制 1 MB 且行数不超过 10000 行）。`);
      } else if (apiErr.code === 'storage_error' || apiErr.status === 500) {
        setErrorMessage(apiErr.message || '存储故障：数据集写入失败，请检查数据库后重试');
      } else {
        setErrorMessage(apiErr.message || '上传处理失败');
      }
    }
  };

  return (
    <div className="modal-overlay" onClick={onClose} role="dialog" aria-modal="true">
      <div className="modal-dialog" onClick={(e) => e.stopPropagation()}>
        <div className="modal-header">
          <h3 className="modal-title">导入外部失效数据集</h3>
          <button
            type="button"
            className="btn btn-sm"
            onClick={onClose}
            aria-label="关闭对话框"
          >
            ✕
          </button>
        </div>

        {errorMessage && (
          <div className="pitfall" role="alert">
            <div className="pitfall-title">上传校验失败</div>
            <div>{errorMessage}</div>
          </div>
        )}

        <form onSubmit={handleSubmit}>
          <div className="form-group">
            <label className="form-label" htmlFor="upload-file">
              选择数据文件 (*.csv)
            </label>
            <input
              id="upload-file"
              type="file"
              accept=".csv,.txt"
              className="form-control"
              onChange={(e) => {
                const f = e.target.files?.[0] || null;
                setFile(f);
                setColumn(null);
                setPreview(null);
                setPreviewError(null);
                setKindTouched(false);
                if (f && !name) {
                  // 默认以文件名（去除后缀与非法字符）作为名称预填
                  const base = f.name.replace(/\.[^/.]+$/, '').toLowerCase().replace(/[^a-z0-9_-]/g, '_');
                  setName(base.slice(0, 40));
                }
              }}
            />
            <span className="form-hint">支持单列失效间隔时间或分组计数序列，首行非数字时自动作表头处理（≤ 1MB）</span>
          </div>

          <div className="form-hint" style={{ margin: '-6px 0 12px' }}>
            没有现成文件？下载格式模板（示例数值）：
            {(Object.keys(KIND_LABELS) as Kind[]).map((kind) => (
              <button key={kind} type="button" className="btn btn-sm" style={{ marginLeft: 6 }} onClick={() => downloadTemplate(kind)}>
                {KIND_LABELS[kind]}
              </button>
            ))}
          </div>

          {previewError && <div className="pitfall" role="status">预览失败：{previewError}</div>}
          {preview && (
            <div className="parch-card" data-testid="upload-preview" style={{ padding: 12, marginBottom: 12 }}>
              <b>共 {preview.n_rows} 行数据{preview.has_header ? '，首行识别为表头' : '，没有表头'}</b>
              {preview.columns.length > 1 && (
                <label style={{ display: 'block', margin: '8px 0' }}>
                  要使用的列：
                  <select
                    aria-label="要使用的列"
                    className="form-control"
                    value={column ?? ''}
                    onChange={(e) => {
                      setColumn(e.target.value === '' ? null : Number(e.target.value));
                      setKindTouched(false);
                    }}
                  >
                    <option value="">请选择</option>
                    {preview.columns.map((c, i) => (
                      <option key={i} value={i}>{c}</option>
                    ))}
                  </select>
                </label>
              )}
              <div className="table-wrap" style={{ maxHeight: 150, overflow: 'auto' }}>
                <table className="academic-table">
                  <thead><tr>{preview.columns.map((c, i) => <th key={i}>{c}</th>)}</tr></thead>
                  <tbody>
                    {preview.sample.map((row, i) => (
                      <tr key={i}>{row.map((cell, j) => <td key={j}>{cell}</td>)}</tr>
                    ))}
                  </tbody>
                </table>
              </div>
              {suggested && (
                <div style={{ marginTop: 8 }}>
                  建议口径：<b>{KIND_LABELS[suggested]}</b>（{CONFIDENCE[preview.confidence ?? ''] ?? preview.confidence}）。{preview.reason}
                </div>
              )}
              {check?.error && (
                <div className="pitfall" role="status">按“{KIND_LABELS[dataKind]}”不能导入：{check.error}</div>
              )}
              {check && !check.error && (alerts.length > 0 ? <FindingList findings={alerts} mode="statement" /> : (
                <div className="chart-note">按“{KIND_LABELS[dataKind]}”体检没有需要注意的问题。</div>
              ))}
            </div>
          )}

          <div className="form-group">
            <label className="form-label" htmlFor="upload-name">
              数据集名称 (英文代号)
            </label>
            <input
              id="upload-name"
              type="text"
              className="form-control"
              placeholder="例如 my_system_data"
              value={name}
              onChange={(e) => setName(e.target.value)}
            />
            <span className="form-hint">仅限 1-40 位小写字母、数字、下划线及减号，不可与已有数据集重名</span>
          </div>

          <div className="form-group">
            <label className="form-label" htmlFor="upload-kind">
              数据口径 (Data Kind)
            </label>
            <select
              id="upload-kind"
              className="form-control"
              value={dataKind}
              onChange={(e) => {
                setKindTouched(true);
                setDataKind(e.target.value as Kind);
              }}
            >
              <option value="interfailure_times">连续失效间隔时间 (interfailure_times)</option>
              <option value="failure_times">累计失效发生时刻 (failure_times)</option>
              <option value="grouped_counts">等间隔分组失效计数 (grouped_counts)</option>
            </select>
          </div>

          <div className="form-group">
            <label className="form-label" htmlFor="upload-unit">
              时间/度量单位 (Unit)
            </label>
            <input
              id="upload-unit"
              type="text"
              className="form-control"
              placeholder="例如 seconds, cpu_seconds, hours, months, executions"
              value={unit}
              onChange={(e) => setUnit(e.target.value)}
            />
          </div>

          {dataKind === 'failure_times' && <div className="form-group">
            <label className="form-label" htmlFor="upload-endtime">
              观测截止时间 (可选，仅用于累计失效时刻)
            </label>
            <input
              id="upload-endtime"
              type="number"
              step="any"
              className="form-control"
              placeholder="如未填写则默认为最后一次失效时刻"
              value={endTime}
              onChange={(e) => setEndTime(e.target.value)}
            />
          </div>}

          <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '10px', marginTop: '20px' }}>
            <button
              type="button"
              className="btn"
              onClick={onClose}
              disabled={isSubmitting}
            >
              取消
            </button>
            <button
              type="submit"
              className="btn btn-primary"
              disabled={isSubmitting}
            >
              {isSubmitting ? '上传校验中...' : '确认导入'}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
};
