/**
 * 工作台主布局：古雅羊皮纸风格顶部导航与底部健康监控
 */

import React from 'react';
import { NavLink, Outlet } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { api } from '../../api/client';

export const AppLayout: React.FC = () => {
  const { data: health, error, isError } = useQuery({
    queryKey: ['health'],
    queryFn: api.getHealth,
    refetchInterval: 15000,
    retry: 1,
  });

  const isDbUnavailable = health?.database === 'unavailable' || health?.status === 'degraded';

  return (
    <div className="app-container">
      {/* 顶部导航 */}
      <header className="top-nav">
        <div className="top-nav-inner">
          <div className="brand-area">
            <NavLink to="/datasets" className="brand-title">
              <span style={{ color: 'var(--rubric)' }}>◆</span> ReliabilityLab
            </NavLink>
            <span className="brand-subtitle">软件可靠性分析工作台</span>
          </div>

          <nav>
            <ul className="nav-links">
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
                <NavLink
                  to="/experiments"
                  className={({ isActive }) => `nav-link ${isActive ? 'active' : ''}`}
                >
                  实验记录
                </NavLink>
              </li>
              <li>
                <span className="nav-link-disabled">
                  对比 <span className="badge-w6">第 6 周</span>
                </span>
              </li>
              <li>
                <span className="nav-link-disabled">
                  诊断 <span className="badge-w6">第 6 周</span>
                </span>
              </li>
              <li>
                <span className="nav-link-disabled">
                  结论 <span className="badge-w6">第 6 周</span>
                </span>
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
        <Outlet />
      </main>

      {/* 页脚状态 */}
      <footer className="app-footer">
        <div className="footer-inner">
          <div>
            <span>ReliabilityLab · 软件可靠性分析与评测系统 (v0.5.0-dev)</span>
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
