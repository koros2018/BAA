/**
 * P8：review.ts renderReviewSummary coverage 展示测试
 *
 * 验证：
 * 1. coverage 存在时渲染可判定率进度条
 * 2. insufficient_evidence=true 时显示"证据不足"提示
 * 3. insufficient_evidence=false 时显示"判定充分"提示
 * 4. coverage 缺失时不渲染 coverage 卡片（向后兼容）
 */
import { describe, it, expect, beforeEach } from 'vitest';
import { renderReviewSummary } from '../components/review';

function cleanBody(): void {
  document.body.innerHTML = '';
}

function makeResult(coverage?: Record<string, unknown>): Record<string, unknown> {
  const result: Record<string, unknown> = {
    status: 'success',
    summary: {
      violations: 3,
      confidence_tier_counts: { confirmed: 1, suspected: 1, needs_review: 1 },
    },
  };
  if (coverage) {
    (result.summary as Record<string, unknown>).coverage = coverage;
  }
  return result;
}

describe('renderReviewSummary coverage', () => {
  beforeEach(cleanBody);

  it('coverage 存在时渲染可判定率进度条', () => {
    const container = document.createElement('div');
    document.body.appendChild(container);
    renderReviewSummary(container, makeResult({
      evaluated_rules: 25,
      applicable_rules: 40,
      ratio: 0.625,
      insufficient_evidence: false,
    }));
    const html = container.innerHTML;
    expect(html).toContain('规则可达性');
    expect(html).toContain('25 / 40');
    expect(html).toContain('63%'); // Math.round(0.625*100)
  });

  it('insufficient_evidence=true 时显示证据不足提示', () => {
    const container = document.createElement('div');
    document.body.appendChild(container);
    renderReviewSummary(container, makeResult({
      evaluated_rules: 0,
      applicable_rules: 10,
      ratio: 0,
      insufficient_evidence: true,
    }));
    const html = container.innerHTML;
    expect(html).toContain('证据不足');
    expect(html).toContain('评分仅供参考');
  });

  it('insufficient_evidence=false 时显示判定充分提示', () => {
    const container = document.createElement('div');
    document.body.appendChild(container);
    renderReviewSummary(container, makeResult({
      evaluated_rules: 30,
      applicable_rules: 30,
      ratio: 1.0,
      insufficient_evidence: false,
    }));
    const html = container.innerHTML;
    expect(html).toContain('判定充分');
  });

  it('coverage 缺失时不渲染 coverage 卡片（向后兼容）', () => {
    const container = document.createElement('div');
    document.body.appendChild(container);
    renderReviewSummary(container, makeResult());
    const html = container.innerHTML;
    expect(html).not.toContain('规则可达性');
  });

  it('coverage ratio=0.333 渲染 33%', () => {
    const container = document.createElement('div');
    document.body.appendChild(container);
    renderReviewSummary(container, makeResult({
      evaluated_rules: 1,
      applicable_rules: 3,
      ratio: 0.333,
      insufficient_evidence: false,
    }));
    expect(container.innerHTML).toContain('33%');
  });
});
