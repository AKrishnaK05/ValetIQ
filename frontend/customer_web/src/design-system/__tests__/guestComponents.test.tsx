import '@testing-library/jest-dom/vitest';
import { describe, expect, it, vi } from 'vitest';
import { fireEvent, render, screen } from '@testing-library/react';
import {
  GuestExpiredTicketState,
  GuestFeedbackForm,
  GuestOtpCard,
  GuestVehicleCard,
} from '../GuestComponents';

describe('ValetIQ Guest Design-System Components', () => {
  it('preserves written feedback when star ratings change', () => {
    const onSubmit = vi.fn();
    render(<GuestFeedbackForm onSubmit={onSubmit} />);

    const textarea = screen.getByLabelText(/Written Feedback/i) as HTMLTextAreaElement;
    fireEvent.change(textarea, { target: { value: 'Smooth pickup at entrance' } });
    fireEvent.click(screen.getByRole('button', { name: 'Waiting Time 4 stars' }));

    expect(textarea.value).toBe('Smooth pickup at entrance');
    fireEvent.click(screen.getByRole('button', { name: /Submit Feedback/i }));
    expect(onSubmit).toHaveBeenCalledWith(
      expect.objectContaining({
        waitingTimeRating: 4,
        writtenFeedback: 'Smooth pickup at entrance',
      })
    );
  });

  it('displays staff-verification notice on OTP card and renders expired ticket state', () => {
    render(
      <>
        <GuestOtpCard otpCode="482915" attemptsRemaining={5} locked={false} />
        <GuestExpiredTicketState />
      </>
    );
    expect(screen.getByText(/Physical handover completes only upon staff verification/i)).toBeInTheDocument();
    expect(screen.getByRole('alert')).toHaveTextContent(/Ticket or QR Unavailable/i);
  });

  it('renders untrusted registration strings safely as text', () => {
    const xss = '<img src=x onerror=alert(1)>';
    render(<GuestVehicleCard registrationNumber={xss} model="Sedan" vehicleType="SEDAN" />);
    expect(screen.getByText(xss)).toBeInTheDocument();
  });
});
