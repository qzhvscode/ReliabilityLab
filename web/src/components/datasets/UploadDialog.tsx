/**
 * 上传数据集对话框
 * 支持 CSV 文件选择、口径、单位与可选观测截止时间输入
 * 精确回显 409、413、422 等后端返回的具体原因
 */

import React, { useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { api, type ApiError } from '../../api/client';

interface UploadDialogProps {
  isOpen: boolean;
  onClose: () => void;
  onSuccess?: (datasetName: string) => void;
}

export const UploadDialog: React.FC<UploadDialogProps> = ({ isOpen, onClose, onSuccess }) => {
  const navigate = useNavigate();
  const [file, setFile] = useState<File | null>(null);
  const [name, setName] = useState('');
  const [dataKind, setDataKind] = useState<'interfailure_times' | 'failure_times' | 'grouped_counts'>('interfailure_times');
  const [unit, setUnit] = useState('seconds');
  const [endTime, setEndTime] = useState<string>('');
  const [isSubmitting, setIsSubmitting] = useState(false);
  const [errorMessage, setErrorMessage] = useState<string | null>(null);

  if (!isOpen) return null;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setErrorMessage(null);

    if (!file) {
      setErrorMessage('请选择需要上传的 CSV 数据文件');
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
      if (endTime.trim()) {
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
                if (f && !name) {
                  // 默认以文件名（去除后缀与非法字符）作为名称预填
                  const base = f.name.replace(/\.[^/.]+$/, '').toLowerCase().replace(/[^a-z0-9_-]/g, '_');
                  setName(base.slice(0, 40));
                }
              }}
            />
            <span className="form-hint">支持单列失效间隔时间或分组计数序列，首行非数字时自动作表头处理（≤ 1MB）</span>
          </div>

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
              onChange={(e) =>
                setDataKind(
                  e.target.value as 'interfailure_times' | 'failure_times' | 'grouped_counts'
                )
              }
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

          <div className="form-group">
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
          </div>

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
