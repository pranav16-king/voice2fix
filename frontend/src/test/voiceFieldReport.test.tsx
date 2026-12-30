import { afterEach, describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { apiClient } from '../api/client';
import { SubmitEvidenceForm } from '../components/evidence/SubmitEvidenceForm';

describe('voice field report', () => {
  afterEach(() => {
    vi.restoreAllMocks();
    vi.unstubAllGlobals();
  });

  it('transcribes an officer recording into the editable report field', async () => {
    const stopTrack = vi.fn();
    const getUserMedia = vi.fn().mockResolvedValue({ getTracks: () => [{ stop: stopTrack }] });
    vi.stubGlobal('navigator', { ...navigator, mediaDevices: { getUserMedia } });

    class FakeRecorder {
      state = 'inactive';
      mimeType = 'audio/webm';
      ondataavailable: ((event: { data: Blob }) => void) | null = null;
      onstop: (() => void) | null = null;
      start() {
        this.state = 'recording';
        this.ondataavailable?.({ data: new Blob(['spoken repair report'], { type: this.mimeType }) });
      }
      stop() {
        this.state = 'inactive';
        this.onstop?.();
      }
    }
    vi.stubGlobal('MediaRecorder', FakeRecorder);
    const post = vi.spyOn(apiClient, 'post').mockResolvedValue({ data: { text: 'Pipe repair complete.' } } as never);

    render(
      <QueryClientProvider client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}>
        <SubmitEvidenceForm onDone={vi.fn()} />
      </QueryClientProvider>,
    );

    fireEvent.click(screen.getByRole('button', { name: 'Record voice report' }));
    fireEvent.click(await screen.findByRole('button', { name: 'Stop voice report' }));

    await waitFor(() => expect(screen.getByLabelText('What was repaired')).toHaveValue('Pipe repair complete.'));
    expect(post).toHaveBeenCalledWith('/stt/transcribe', expect.any(FormData), { timeout: 60_000 });
    expect(stopTrack).toHaveBeenCalled();
  });
});
