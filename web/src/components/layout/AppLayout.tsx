/**
 * 工作台主布局：古雅羊皮纸风格顶部导航与底部健康监控
 */

import React from 'react';
import { NavLink, Outlet } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { api } from '../../api/client';
import { RlabMark } from './RlabMark';

export const AppLayout: React.FC = () => {
  const isMockMode = import.meta.env.VITE_MOCK === 'true';

  const { data: health, error, isError } = useQuery({
    queryKey: ['health'],
    queryFn: api.getHealth,
    refetchInterval: 15000,
    retry: 1,
  });

  const isDbUnavailable = health?.database === 'unavailable' || health?.status === 'degraded';

  return (
    <div className="app-container">
      {/* 模拟演示模式常驻醒目标识（必须常驻顶部，截屏可见） */}
      {isMockMode && (
        <div className="mock-banner" role="status">
          <span className="mock-banner-tag">模拟模式</span>
          <span className="mock-banner-text">
            当前页面展示为前端预置模拟数据，非后端真实计算结果！严禁将模拟演示数据作为科研或工程结论。
          </span>
        </div>
      )}

      {/* 顶部导航 */}
      <header className="top-nav">
        <div className="top-nav-inner">
          <div className="brand-area">
            <NavLink to="/datasets" className="brand-title">
              <RlabMark className="brand-mark" /> ReliabilityLab
            </NavLink>
            <span className="brand-subtitle">软件可靠性分析工作台</span>
          </div>

          <nav>
            <ul className="nav-links">
              <li>
                {/* 独立的静态页，不经过前端路由 */}
                <a href="/intro.html" className="nav-link">
                  介绍
                </a>
              </li>
              <li>
                <NavLink to="/questions" className={({ isActive }) => `nav-link ${isActive ? 'active' : ''}`}>
                  三问
                </NavLink>
              </li>
              <li>
                <NavLink
                  to="/datasets"
                  className={({ isActive }) => `nav-link ${isActive ? 'active' : ''}`}
                >
                  数据
                </NavLink>
              </li>
              <li>
                <NavLink
                  to="/modeling"
                  className={({ isActive }) => `nav-link ${isActive ? 'active' : ''}`}
                >
                  建模
                </NavLink>
              </li>
              <li>
                <NavLink to="/custom" className={({ isActive }) => `nav-link ${isActive ? 'active' : ''}`}>
                  自定义
                </NavLink>
              </li>
              <li>
                <NavLink
                  to="/experiments"
                  className={({ isActive }) => `nav-link ${isActive ? 'active' : ''}`}
                >
                  实验记录
                </NavLink>
              </li>
              <li>
                <NavLink
                  to="/compare"
                  className={({ isActive }) => `nav-link ${isActive ? 'active' : ''}`}
                >
                  对比
                </NavLink>
              </li>
              <li>
                <NavLink
                  to="/diagnose"
                  className={({ isActive }) => `nav-link ${isActive ? 'active' : ''}`}
                >
                  诊断
                </NavLink>
              </li>
              <li>
                <NavLink to="/survey" className={({ isActive }) => 'nav-link' + (isActive ? ' active' : '')}>
                  横向报告
                </NavLink>
              </li>
              <li>
                <NavLink to="/simulation" className={({ isActive }) => 'nav-link' + (isActive ? ' active' : '')}>
                  模拟
                </NavLink>
              </li>
              <li>
                <NavLink to="/audit" className={({ isActive }) => `nav-link ${isActive ? 'active' : ''}`}>
                  审计
                </NavLink>
              </li>
              <li>
                <NavLink
                  to="/conclusion"
                  className={({ isActive }) => `nav-link ${isActive ? 'active' : ''}`}
                >
                  结论
                </NavLink>
              </li>
            </ul>
          </nav>
        </div>
      </header>

      {/* 数据库/服务异常全站警示条 */}
      {isError && (
        <div
          className="pitfall"
          style={{ margin: 0, borderRadius: 0, borderBottom: '1px solid var(--rubric)' }}
          role="alert"
        >
          <div className="pitfall-title">【系统警示】API 服务无法连通</div>
          <div>无法连接至后端服务：{(error as Error)?.message || '网络连接被拒绝'}。请确保后端 API（端口 8000）已启动。</div>
        </div>
      )}

      {health && isDbUnavailable && (
        <div
          className="pitfall"
          style={{ margin: 0, borderRadius: 0, borderBottom: '1px solid var(--rubric)' }}
          role="alert"
        >
          <div className="pitfall-title">【系统警示】数据库服务不可用</div>
          <div>后端服务运行中，但持久化数据库离线：{health.detail || '数据库不可用'}。部分数据保存和实验读取功能可能受限。</div>
        </div>
      )}

      {/* 主视图区域 */}
      <main className="main-content">
        {isError && !isMockMode ? (
          <div className="parch-card" style={{ maxWidth: 760, margin: '40px auto', padding: '36px 40px' }}>
            <div className="parchment-chart-badge" style={{ borderColor: 'var(--rubric)', color: 'var(--rubric)' }}>
              后端服务脱机
            </div>
            <h2 style={{ fontSize: '20px', margin: '14px 0 10px', color: 'var(--rubric)' }}>
              后端 API 服务未连接 (http://127.0.0.1:8000)
            </h2>
            <p style={{ lineHeight: 1.7, color: 'var(--ink-soft)' }}>
              本项目严格遵循<b>「前端只展示后端算出的结果」</b>设计规范。未启动后端服务时，工作台拒绝自动伪造、估算或平滑任何模型参数、指标与推荐决策。
            </p>

            <div className="decree-block" style={{ marginTop: 20 }}>
              <div className="decree-title">启动后端真实计算服务</div>
              <p style={{ margin: '8px 0 6px', fontSize: '13px' }}>
                请在 <code>api/</code> 目录下运行：
              </p>
              <pre style={{ background: '#EAE1CE', padding: '10px 14px', borderRadius: 4, fontFamily: 'monospace', fontSize: '13px', overflowX: 'auto' }}>
                cd api{'\n'}uvicorn reliabilitylab_api.main:app --reload
              </pre>
            </div>

            <div className="decree-block" style={{ marginTop: 16 }}>
              <div className="decree-title">以模拟数据模式预览界面</div>
              <p style={{ margin: '8px 0 6px', fontSize: '13px' }}>
                若需在无后端环境下预览前端排版与交互，请运行模拟模式（界面顶部将固定显示模拟数据水印）：
              </p>
              <pre style={{ background: '#EAE1CE', padding: '10px 14px', borderRadius: 4, fontFamily: 'monospace', fontSize: '13px', overflowX: 'auto' }}>
                npm run dev:mock
              </pre>
            </div>
          </div>
        ) : (
          <Outlet />
        )}
      </main>

      {/* 页脚状态 */}
      <footer className="app-footer">
        <div className="footer-inner">
          <div>
            <span>ReliabilityLab · 软件可靠性分析与评测系统</span>
          </div>
          <div className="health-indicator">
            {isError ? (
              <>
                <span className="health-dot unavailable" />
                <span style={{ color: 'var(--rubric)' }}>API 服务离线</span>
              </>
            ) : health?.status === 'ok' && health?.database === 'ok' ? (
              <>
                <span className="health-dot" />
                <span>服务与数据库连接正常</span>
              </>
            ) : (
              <>
                <span className="health-dot degraded" />
                <span style={{ color: 'var(--rubric)' }}>
                  数据库不可用 ({health?.detail || 'degraded'})
                </span>
              </>
            )}
          </div>
        </div>
      </footer>
    </div>
  );
};
