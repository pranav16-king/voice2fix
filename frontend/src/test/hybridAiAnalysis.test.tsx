import { afterEach, describe, expect, it, vi } from 'vitest';
import { cleanup, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { ThemeProvider } from '../theme/ThemeProvider';
import { TranslatorProvider } from '../i18n/TranslatorProvider';
import { apiClient } from '../api/client';
import {
  HybridAiAnalysisCard,
  type HybridAnalysisResult,
} from '../components/intelligence/HybridAiAnalysisCard';

const sampleAnalysis: HybridAnalysisResult = {
  decision_state: 'NEEDS_HUMAN_REVIEW',
  human_review_reason: 'Cross-validation detected a negation conflict on water supply status.',
  language: 'mr',
  language_variant: 'romanized_marathi',
  policy_version: 'V2',
  location: {
    district: 'Nanded',
    area: 'CIDCO',
    landmark: 'Near SGGS College',
    candidates: ['Vishnupuri'],
  },
  issues: [
    {
      issue_code: 'ISS-001',
      issue_key: 'water_leakage',
      category: 'WATER_LEAKAGE',
      category_id: 'C003',
      description: 'Main pipeline burst causing stagnant water near college gate.',
      department: 'Water Supply Department',
      supporting_evidence: '3 divas pasun paani yet nahi ani pipeline phutli aahe',
      is_sensitive: false,
    },
    {
      issue_code: 'ISS-002',
      issue_key: 'harassment_complaint',
      category: 'CITIZEN_SAFETY',
      category_id: 'C014',
      description: 'Reported intimidation during inspection follow-up.',
      department: null,
      supporting_evidence: 'threatening behaviour reported by resident',
      is_sensitive: true,
    },
  ],
  missing_information: {
    required_fields: ['exact_ward_number', 'contact_window'],
    missing_fields: ['exact_ward_number'],
    questions: ['Which ward number covers this street segment?'],
  },
  cross_validation: {
    agreements: ['location_match:CIDCO', 'issue_match:water_leakage'],
    disagreements: ['negation_conflict:water_supply_active'],
    negation_consistent: false,
    location_consistent: true,
    duration_consistent: true,
    category_grounded: true,
  },
  heuristic_score: 0.72,
  score_type: 'heuristic_uncalibrated',
  sensitive_indicators: ['harassment_keyword_flag'],
  nlp_details: {
    spacy_mode: 'hybrid_blank_mr',
    provider_used: 'groq',
    model_used: 'llama-3.3-70b-versatile',
    fallback_used: true,
    entities: [
      { label: 'LOC', text: 'CIDCO' },
      { label: 'FAC', text: 'SGGS College' },
    ],
    negations: ['yet nahi'],
    temporal_expressions: ['3 divas pasun'],
    numeric_values: ['3'],
    infrastructure_terms: ['pipeline'],
    latency_ms: 412,
  },
};

function mountCard(ticketId = 'GRV-20261230-0042', userRole?: string) {
  return render(
    <ThemeProvider>
      <TranslatorProvider>
        <HybridAiAnalysisCard ticketId={ticketId} userRole={userRole} />
      </TranslatorProvider>
    </ThemeProvider>,
  );
}

afterEach(() => {
  cleanup();
  vi.restoreAllMocks();
});

describe('HybridAiAnalysisCard', () => {
  it('displays summary KPIs, Romanized Marathi variant, issues, evidence quotes, policy version, and uncalibrated heuristic score label', async () => {
    vi.spyOn(apiClient, 'get').mockResolvedValue({ data: sampleAnalysis });
    const postSpy = vi.spyOn(apiClient, 'post');

    mountCard('GRV-20261230-0042', 'officer');

    expect(await screen.findByText('Hybrid AI Analysis')).toBeInTheDocument();
    expect(screen.getByText('spaCy + LLM + Policy Engine')).toBeInTheDocument();
    expect(screen.getByText('Needs Human Review')).toBeInTheDocument();
    expect(screen.getByText('Detected issues')).toBeInTheDocument();
    expect(screen.getByText('2')).toBeInTheDocument();
    expect(screen.getByText('Marathi')).toBeInTheDocument();
    expect(screen.getByText('Romanized Marathi')).toBeInTheDocument();
    expect(screen.getByText('V2')).toBeInTheDocument();
    expect(screen.getByText('Heuristic score (uncalibrated)')).toBeInTheDocument();
    expect(screen.getByText('0.72')).toBeInTheDocument();

    expect(screen.getByText('Water Supply Department')).toBeInTheDocument();
    expect(screen.getByText('Pending policy review')).toBeInTheDocument();
    expect(
      screen.getByText(/3 divas pasun paani yet nahi ani pipeline phutli aahe/),
    ).toBeInTheDocument();
    expect(
      screen.getByText(/Cross-validation detected a negation conflict/),
    ).toBeInTheDocument();
    expect(
      screen.getByText('Which ward number covers this street segment?'),
    ).toBeInTheDocument();
    expect(screen.getByText('harassment_keyword_flag')).toBeInTheDocument();
    expect(screen.getByText('Sensitive')).toBeInTheDocument();
    expect(postSpy).not.toHaveBeenCalled();
  });

  it('keeps Technical analysis details collapsed by default and reveals agreements, disagreements, entities, and negations on click', async () => {
    vi.spyOn(apiClient, 'get').mockResolvedValue({ data: sampleAnalysis });

    mountCard('GRV-20261230-0042', 'admin');

    const toggle = await screen.findByRole('button', {
      name: /Technical analysis details/i,
    });
    expect(toggle).toHaveAttribute('aria-expanded', 'false');
    expect(screen.queryByText('location_match:CIDCO')).toBeNull();
    expect(screen.queryByText('negation_conflict:water_supply_active')).toBeNull();
    expect(screen.queryByText('yet nahi')).toBeNull();

    fireEvent.click(toggle);

    expect(toggle).toHaveAttribute('aria-expanded', 'true');
    expect(screen.getByText('location_match:CIDCO')).toBeInTheDocument();
    expect(screen.getByText('negation_conflict:water_supply_active')).toBeInTheDocument();
    expect(screen.getByText('LOC: CIDCO')).toBeInTheDocument();
    expect(screen.getByText('FAC: SGGS College')).toBeInTheDocument();
    expect(screen.getByText('yet nahi')).toBeInTheDocument();
    expect(screen.getByText('3 divas pasun')).toBeInTheDocument();
    expect(screen.getByText('pipeline')).toBeInTheDocument();
    expect(screen.getByText('hybrid_blank_mr')).toBeInTheDocument();
    expect(screen.getByText('groq')).toBeInTheDocument();
    expect(screen.getByText('llama-3.3-70b-versatile')).toBeInTheDocument();
    expect(screen.getByText('Fallback used')).toBeInTheDocument();
  });

  it('masks sensitive indicators and sensitive badges when userRole is citizen', async () => {
    vi.spyOn(apiClient, 'get').mockResolvedValue({ data: sampleAnalysis });

    mountCard('GRV-20261230-0042', 'citizen');

    expect(await screen.findByText('Water Supply Department')).toBeInTheDocument();
    expect(screen.queryByTestId('sensitive-indicators-panel')).toBeNull();
    expect(screen.queryByText('harassment_keyword_flag')).toBeNull();
    expect(screen.queryByText('Sensitive')).toBeNull();
  });

  it('handles 404 unanalyzed response cleanly and triggers POST only when Run Hybrid Analysis is clicked', async () => {
    const getSpy = vi.spyOn(apiClient, 'get').mockRejectedValue({
      response: { status: 404 },
    });
    const postSpy = vi.spyOn(apiClient, 'post').mockResolvedValue({
      data: {
        ...sampleAnalysis,
        decision_state: 'VALIDATED',
        human_review_reason: null,
        sensitive_indicators: [],
      },
    });

    mountCard('GRV-20261230-0099', 'supervisor');

    expect(
      await screen.findByText('No hybrid analysis recorded yet.'),
    ).toBeInTheDocument();
    expect(screen.queryByRole('alert')).toBeNull();
    expect(getSpy).toHaveBeenCalledWith(
      '/intelligence/hybrid/ticket/GRV-20261230-0099',
      expect.objectContaining({ signal: expect.any(AbortSignal) }),
    );
    expect(postSpy).not.toHaveBeenCalled();

    fireEvent.click(screen.getByRole('button', { name: /Run Hybrid Analysis/i }));

    await waitFor(() =>
      expect(postSpy).toHaveBeenCalledWith(
        '/intelligence/hybrid/ticket/GRV-20261230-0099',
        {},
      ),
    );
    expect(await screen.findByText('Validated')).toBeInTheDocument();
  });
});
