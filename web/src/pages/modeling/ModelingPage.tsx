/**
 * 新建实验页面 (/modeling)
 * 数据集选择、多模型勾选与能力提示、评测模式参数配置与提交运行
 * 严守红线：前端仅做表单输入校验，运算执行严格依赖后端并原样呈现状态
 */

import React, { useState, useEffect } from 'react';
import { useSearchParams, Link } from 'react-router-dom';
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query';
import { api } from '../../api/client';
import { JobProgress } from '../../components/common/JobProgress';
import type { ExperimentRequest } from '../../types/api';

const FAMILY_LABELS: Record<string, string> = {
  classical: '经典可靠性模型',
  ai: '人工智能模型',
  timeseries: '时间序列模型',
};

export const ModelingPage: React.FC = () => {
  const [searchParams, setSearchParams] = useSearchParams();
  // 任务号放在地址里，刷新页面后仍能看到进度
  const jobId = searchParams.get('job');
  const setJob = (id: string | null) => {
    const next = new URLSearchParams(searchParams);
    if (id) next.set('job', id);
    else next.delete('job');
    setSearchParams(next, { replace: true });
  };
  const preselectedDataset = searchParams.get('dataset');

  const { data: datasets, isLoading: isDatasetsLoading } = useQuery({
    queryKey: ['datasets'],
    queryFn: api.getDatasets,
  });

  const { data: models, isLoading: isModelsLoading } = useQuery({
    queryKey: ['models'],
    queryFn: api.getModels,
  });

  // 用户自己添加的模型显示简介并可以删除；内置模型不在这个列表中
  const client = useQueryClient();
  const { data: customModels } = useQuery({
    queryKey: ['custom-models'],
    queryFn: api.getCustomModels,
  });
  const removeModel = useMutation({
    mutationFn: api.deleteCustomModel,
    onSuccess: (_, key) => setSelectedModels((prev) => prev.filter((k) => k !== key)),
    // 失败时也刷新：模型可能已在别的页面删除
    onSettled: () =>
      Promise.all([
        client.invalidateQueries({ queryKey: ['models'] }),
        client.invalidateQueries({ queryKey: ['custom-models'] }),
      ]),
  });

  // 表单状态
  const [selectedDataset, setSelectedDataset] = useState<string>('');
  const [selectedModels, setSelectedModels] = useState<string[]>(['go', 'mo', 'jm']);
  const [mode, setMode] = useState<'holdout' | 'rolling'>('holdout');
  const [nTrain, setNTrain] = useState<number>(80);
  const [nTest, setNTest] = useState<number>(30);
  const [rollingStart, setRollingStart] = useState<number>(68);
  const [refitEvery, setRefitEvery] = useState<number>(1);
  const [tune, setTune] = useState<boolean>(false);
  const [seed, setSeed] = useState<number>(0);

  const [isPosting, setIsSubmitting] = useState(false);
  const isSubmitting = isPosting || jobId != null;
  const [formError, setFormError] = useState<string | null>(null);

  // 初始化数据集选择
  useEffect(() => {
    if (datasets && datasets.length > 0) {
      if (preselectedDataset && datasets.some((d) => d.name === preselectedDataset)) {
        setSelectedDataset(preselectedDataset);
      } else {
        setSelectedDataset((prev) => (prev ? prev : datasets[0].name));
      }
    }
  }, [datasets, preselectedDataset]);

  // 当数据集切换时，自适应调整推荐初始参数
  const currentDatasetMeta = datasets?.find((d) => d.name === selectedDataset);
  const grouped = currentDatasetMeta?.data_kind === 'grouped_counts' ||
    currentDatasetMeta?.data_kind === 'cumulative_counts';
  const groupedObservations = useQuery({
    queryKey: ['modeling-groups', selectedDataset],
    enabled: Boolean(grouped && selectedDataset),
    queryFn: () => api.getDatasetObservations(selectedDataset),
  });
  const nFailures = grouped ? groupedObservations.data?.groups?.length : currentDatasetMeta?.n_failures;
  const availableModels = grouped ? models?.filter(model => model.supports_grouped) : models;
  useEffect(() => {
    if (grouped && models) setSelectedModels(previous => previous.filter(key =>
      models.some(model => model.key === key && model.supports_grouped)));
  }, [grouped, models]);
  useEffect(() => {
    if (nFailures != null) {
      const train = Math.max(10, Math.floor(nFailures * 0.75));
      const test = Math.max(1, nFailures - train);
      setNTrain(train);
      setNTest(test);
      setRollingStart(Math.max(15, Math.floor(nFailures * 0.5)));
    }
  }, [nFailures]);

  // 提示在页面顶部，提交按钮在底部：出错时滚到提示处
  useEffect(() => {
    if (formError) document.querySelector('.modeling-page')?.scrollIntoView?.();
  }, [formError]);

  const toggleModel = (key: string) => {
    setSelectedModels((prev) =>
      prev.includes(key) ? prev.filter((k) => k !== key) : [...prev, key]
    );
  };

  const handleSelectAllModels = () => {
    if (!availableModels) return;
    setSelectedModels(availableModels.map((m) => m.key));
  };

  const handleSelectClassicalOnly = () => {
    if (!availableModels) return;
    setSelectedModels(availableModels.filter((m) => m.family === 'classical').map((m) => m.key));
  };

  const handleClearModels = () => {
    setSelectedModels([]);
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setFormError(null);

    if (!selectedDataset) {
      setFormError('还没有选定数据集，请等列表加载完成');
      return;
    }

    // M1 校验：未选模型不能提交
    if (selectedModels.length === 0) {
      setFormError('必须至少选择一个评估模型');
      return;
    }

    // M1 校验：留出评测 n_train + n_test 超过 n 时给出提示
    if (mode === 'holdout' && nFailures != null) {
      if (nTrain <= 0 || nTest <= 0) {
        setFormError('训练点数和测试点数必须为正整数');
        return;
      }
      if (nTrain + nTest > (nFailures ?? 0)) {
        setFormError(
          `留出训练点数 (${nTrain}) + 测试点数 (${nTest}) = ${nTrain + nTest}，已超过数据集样本总量 (${(nFailures ?? 0)})`
        );
        return;
      }
    }

    if (mode === 'rolling' && nFailures != null) {
      if (rollingStart <= 0 || rollingStart >= (nFailures ?? 0)) {
        setFormError(`滚动起始点必须在 1 至 ${(nFailures ?? 0) - 1} 之间`);
        return;
      }
    }

    const payload: ExperimentRequest = {
      dataset: selectedDataset,
      models: selectedModels,
      mode,
      tune: grouped ? false : tune,
      seed,
      holdout_mode: 'conditional',
    };

    if (mode === 'holdout') {
      payload.n_train = nTrain;
      payload.n_test = nTest;
    } else {
      payload.rolling = {
        start: rollingStart,
        refit_every: refitEvery,
      };
    }

    try {
      setIsSubmitting(true);
      const job = await api.createJob(payload);
      setIsSubmitting(false);
      setJob(job.id);
      document.querySelector('.modeling-page')?.scrollIntoView?.();
    } catch (err: unknown) {
      setIsSubmitting(false);
      // M2: 详细显示后端返回的错误原因
      const msg = err instanceof Error ? err.message : '运行实验失败';
      setFormError(msg);
    }
  };

  return (
    <div className="modeling-page">
      <header className="page-header">
        <div className="page-kicker">模型求解与评测运行</div>
        <div className="page-title">
          <span>新建可靠性建模实验</span>
          <Link to="/custom#model-advisor" className="btn btn-sm" state={{
            dataset: selectedDataset, models: selectedModels, mode, nTrain: mode === 'rolling' ? rollingStart : nTrain,
            nTest, refitEvery, tune, seed,
          }}>帮我找模型</Link>
          <Link to="/experiments" className="btn btn-sm">
            查看历史实验记录 →
          </Link>
        </div>
        <div className="ornament">
          <span />
        </div>
      </header>

      {formError && (
        <div className="pitfall" role="alert" data-testid="modeling-error-alert">
          <div className="pitfall-title">实验配置校验未通过</div>
          <div>{formError}</div>
        </div>
      )}

      {jobId && <JobProgress key={jobId} id={jobId} onClose={() => setJob(null)} />}

      <form onSubmit={handleSubmit}>
        {/* 1. 数据集选择 */}
        <section className="parch-card" style={{ marginBottom: '20px' }}>
          <div className="section-title">
            <span className="n">壹</span> 选择目标数据集
          </div>

          {isDatasetsLoading ? (
            <div>加载数据集列表中...</div>
          ) : (
            <div style={{ display: 'flex', alignItems: 'baseline', gap: '16px', flexWrap: 'wrap' }}>
              <div className="form-group" style={{ minWidth: '240px', margin: 0 }}>
                <label className="form-label" htmlFor="model-dataset-select">
                  评测数据集 (Dataset)
                </label>
                <select
                  id="model-dataset-select"
                  className="form-control"
                  value={selectedDataset}
                  onChange={(e) => setSelectedDataset(e.target.value)}
                  disabled={isSubmitting}
                >
                  {datasets?.map((d) => (
                    <option key={d.name} value={d.name}>
                      {d.name} ({d.data_kind}, n={d.n_failures}, {d.unit})
                    </option>
                  ))}
                </select>
              </div>

              {currentDatasetMeta && (
                <div style={{ fontSize: '13px', color: 'var(--ink-soft)' }}>
                  当前样本量：<b>{(nFailures ?? 0)}</b> · 口径：<b>{currentDatasetMeta.data_kind}</b> · 单位：<b>{currentDatasetMeta.unit}</b>
                </div>
              )}
            </div>
          )}
        </section>

        {/* 2. 候选模型多选与能力说明 */}
        <section className="parch-card" style={{ marginBottom: '20px' }}>
          <div
            style={{
              display: 'flex',
              alignItems: 'baseline',
              justifyContent: 'space-between',
              flexWrap: 'wrap',
              gap: '12px',
              borderBottom: '3px double var(--rule)',
              paddingBottom: '6px',
              marginBottom: '14px',
            }}
          >
            <div className="section-title" style={{ border: 'none', margin: 0, padding: 0 }}>
              <span className="n">贰</span> 候选可靠性模型
            </div>
            <div style={{ display: 'flex', gap: '8px' }}>
              <button
                type="button"
                className="btn btn-sm"
                onClick={handleSelectAllModels}
                disabled={isSubmitting}
              >
                全选
              </button>
              <button
                type="button"
                className="btn btn-sm"
                onClick={handleSelectClassicalOnly}
                disabled={isSubmitting}
              >
                仅经典模型
              </button>
              <button
                type="button"
                className="btn btn-sm"
                onClick={handleClearModels}
                disabled={isSubmitting}
              >
                清空
              </button>
            </div>
          </div>

          {isModelsLoading ? (
            <div>加载模型注册表中...</div>
          ) : (
            <div
              style={{
                display: 'grid',
                gridTemplateColumns: 'repeat(auto-fit, minmax(280px, 1fr))',
                gap: '12px',
              }}
            >
              {availableModels?.map((m) => {
                const isChecked = selectedModels.includes(m.key);
                const custom = customModels?.find((row) => row.key === m.key);
                return (
                  <div key={m.key} style={{ position: 'relative' }}>
                  <label
                    style={{
                      height: '100%',
                      boxSizing: 'border-box',
                      display: 'flex',
                      flexDirection: 'column',
                      gap: '4px',
                      padding: '10px 12px',
                      background: isChecked ? 'var(--parch-hi)' : 'var(--canvas-bg)',
                      border: isChecked ? '1.5px solid var(--rubric)' : '1px solid var(--rule)',
                      borderRadius: '2px',
                      cursor: isSubmitting ? 'not-allowed' : 'pointer',
                      transition: 'all 0.15s ease',
                    }}
                  >
                    <div style={{ display: 'flex', alignItems: 'center', gap: '8px', flexWrap: 'wrap', paddingRight: custom ? '60px' : 0 }}>
                      <input
                        type="checkbox"
                        checked={isChecked}
                        onChange={() => toggleModel(m.key)}
                        disabled={isSubmitting}
                        style={{ accentColor: 'var(--rubric)' }}
                      />
                      <b className="font-mono" style={{ fontSize: '15px', color: 'var(--rubric)' }}>
                        {m.name}
                      </b>
                      <span className="badge" style={{ fontSize: '11px' }}>
                        {custom ? '自定义模型' : FAMILY_LABELS[m.family] || m.family}
                      </span>
                    </div>

                    <div style={{ fontSize: '12.5px', color: 'var(--ink)' }}>
                      {custom ? custom.display_name : m.full_name}
                    </div>

                    <div style={{ fontSize: '11.5px', color: 'var(--ink-soft)' }}>
                      {custom ? custom.description : m.assumptions?.[0] || '—'}
                    </div>
                    {custom && (
                      <div className="font-mono" style={{ fontSize: '11px', color: 'var(--ink-soft)', overflowWrap: 'anywhere' }}>
                        m(t) = {custom.expression}
                      </div>
                    )}
                  </label>
                  {custom && (
                    <button
                      type="button"
                      className="btn btn-sm"
                      style={{ position: 'absolute', top: '8px', right: '8px' }}
                      aria-label={`删除模型 ${m.key}`}
                      disabled={isSubmitting || removeModel.isPending}
                      onClick={() =>
                        window.confirm(`删除自定义模型 ${m.key}（${custom.display_name}）？已有实验不受影响。`) &&
                        removeModel.mutate(m.key)
                      }
                    >
                      删除
                    </button>
                  )}
                  </div>
                );
              })}
            </div>
          )}

          {removeModel.error && (
            <div className="pitfall" role="alert" style={{ marginTop: '10px' }}>
              {(removeModel.error as Error).message}
            </div>
          )}

          <div style={{ marginTop: '10px', fontSize: '12px', color: 'var(--ink-soft)' }}>
            已选 <b>{selectedModels.length}</b> 个模型。注：留出评测与滚动一步评测将对选定模型分别求解并保存记录。
          </div>
        </section>

        {/* 3. 评测模式与参数设置 */}
        <section className="parch-card" style={{ marginBottom: '24px' }}>
          <div className="section-title">
            <span className="n">叁</span> 评测策略与切分参数
          </div>

          <div style={{ display: 'flex', gap: '24px', marginBottom: '16px', flexWrap: 'wrap' }}>
            <label style={{ display: 'flex', alignItems: 'center', gap: '8px', cursor: 'pointer' }}>
              <input
                type="radio"
                name="eval_mode"
                value="holdout"
                checked={mode === 'holdout'}
                onChange={() => setMode('holdout')}
                disabled={isSubmitting}
                style={{ accentColor: 'var(--rubric)' }}
              />
              <b style={{ fontSize: '14.5px' }}>时间顺序留出评测 (Holdout)</b>
            </label>

            <label style={{ display: 'flex', alignItems: 'center', gap: '8px', cursor: 'pointer' }}>
              <input
                type="radio"
                name="eval_mode"
                value="rolling"
                checked={mode === 'rolling'}
                onChange={() => setMode('rolling')}
                disabled={isSubmitting}
                style={{ accentColor: 'var(--rubric)' }}
              />
              <b style={{ fontSize: '14.5px' }}>滚动一步步进评测 (Rolling Step)</b>
            </label>
          </div>

          {mode === 'holdout' ? (
            <div
              style={{
                background: 'var(--canvas-bg)',
                border: '1px solid var(--rule)',
                padding: '16px',
                borderRadius: '2px',
                display: 'grid',
                gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))',
                gap: '16px',
              }}
            >
              <div className="form-group" style={{ margin: 0 }}>
                <label className="form-label" htmlFor="param-ntrain">
                  训练样本点数 (n_train)
                </label>
                <input
                  id="param-ntrain"
                  type="number"
                  className="form-control"
                  value={nTrain}
                  onChange={(e) => setNTrain(parseInt(e.target.value) || 0)}
                  disabled={isSubmitting}
                  min={1}
                />
                <span className="form-hint">前 n_train 个观测用于模型拟合</span>
              </div>

              <div className="form-group" style={{ margin: 0 }}>
                <label className="form-label" htmlFor="param-ntest">
                  测试样本点数 (n_test)
                </label>
                <input
                  id="param-ntest"
                  type="number"
                  className="form-control"
                  value={nTest}
                  onChange={(e) => setNTest(parseInt(e.target.value) || 0)}
                  disabled={isSubmitting}
                  min={1}
                />
                <span className="form-hint">随后 n_test 个观测用于预测精度评估</span>
              </div>
            </div>
          ) : (
            <div
              style={{
                background: 'var(--canvas-bg)',
                border: '1px solid var(--rule)',
                padding: '16px',
                borderRadius: '2px',
                display: 'grid',
                gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))',
                gap: '16px',
              }}
            >
              <div className="form-group" style={{ margin: 0 }}>
                <label className="form-label" htmlFor="param-roll-start">
                  初始历史窗口长度 (start)
                </label>
                <input
                  id="param-roll-start"
                  type="number"
                  className="form-control"
                  value={rollingStart}
                  onChange={(e) => setRollingStart(parseInt(e.target.value) || 0)}
                  disabled={isSubmitting}
                  min={5}
                />
                <span className="form-hint">首个预测点前的初始学习序列长度</span>
              </div>

              <div className="form-group" style={{ margin: 0 }}>
                <label className="form-label" htmlFor="param-refit">
                  重新拟合步长 (refit_every)
                </label>
                <input
                  id="param-refit"
                  type="number"
                  className="form-control"
                  value={refitEvery}
                  onChange={(e) => setRefitEvery(parseInt(e.target.value) || 1)}
                  disabled={isSubmitting}
                  min={1}
                />
                <span className="form-hint">每隔多少步重新执行优化求解器（默认 1）</span>
              </div>
            </div>
          )}

          {/* 调参与种子配置 */}
          <div
            style={{
              marginTop: '16px',
              display: 'flex',
              alignItems: 'center',
              justifyContent: 'space-between',
              flexWrap: 'wrap',
              gap: '12px',
            }}
          >
            <label style={{ display: 'flex', alignItems: 'center', gap: '8px', cursor: 'pointer' }}>
              <input
                type="checkbox"
                checked={tune}
                onChange={(e) => setTune(e.target.checked)}
                disabled={isSubmitting}
                style={{ accentColor: 'var(--rubric)' }}
              />
              <span style={{ fontSize: '13.5px', fontWeight: 600 }}>
                在训练段内自动寻优调参 (针对 BP / SVR 模型)
              </span>
            </label>

            <div style={{ display: 'flex', alignItems: 'center', gap: '8px' }}>
              <span style={{ fontSize: '13px', color: 'var(--ink-soft)' }}>随机种子 (Seed)：</span>
              <input
                type="number"
                className="form-control"
                style={{ width: '80px', padding: '2px 6px' }}
                value={seed}
                onChange={(e) => setSeed(parseInt(e.target.value) || 0)}
                disabled={isSubmitting}
              />
            </div>
          </div>
        </section>

        {/* 提交控制区 */}
        <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'flex-end', gap: '16px' }}>
          {isSubmitting && (
            <span style={{ color: 'var(--rubric)', fontStyle: 'italic', fontSize: '14px' }}>
              实验在后台运行，进度见页面顶部
            </span>
          )}
          <button
            type="submit"
            className="btn btn-primary"
            style={{ padding: '8px 24px', fontSize: '15px' }}
            disabled={isSubmitting || !selectedDataset}
          >
            {isSubmitting ? '实验运行中...' : '开始运行实验 ➔'}
          </button>
        </div>
      </form>
    </div>
  );
};
