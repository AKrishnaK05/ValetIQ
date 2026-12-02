export interface LifecycleStep {
  key: string;
  label: string;
}

export const PARKING_STEPS: LifecycleStep[] = [
  { key: 'REQUESTED', label: 'Collection requested' },
  { key: 'COLLECTION_ASSIGNED', label: 'Valet assigned' },
  { key: 'RECEIVED', label: 'Vehicle received' },
  { key: 'PARKING_ASSIGNED', label: 'Parking in progress' },
  { key: 'PARKED', label: 'Vehicle safely parked' },
];

export const RETRIEVAL_STEPS: LifecycleStep[] = [
  { key: 'RETRIEVAL_REQUESTED', label: 'Retrieval requested' },
  { key: 'RETRIEVAL_ASSIGNED', label: 'Valet assigned' },
  { key: 'RETRIEVING', label: 'Retrieval in progress' },
  { key: 'ON_THE_WAY', label: 'Approaching pickup desk' },
  { key: 'READY_FOR_PICKUP', label: 'Vehicle ready' },
];

export interface GuestLifecyclePresentation {
  phase: 'collection' | 'parked' | 'retrieval' | 'ready' | 'completed' | 'cancelled' | 'unknown';
  headline: string;
  description: string;
  badgeLabel: string;
  parkingStepIndex: number;
  retrievalStepIndex: number;
  canRequestRetrieval: boolean;
  showHandoverCode: boolean;
  isTerminal: boolean;
}

export function mapGuestLifecycle(status: string, retrievalOnTheWay = false): GuestLifecyclePresentation {
  switch (status) {
    case 'REQUESTED':
      return {
        phase: 'collection',
        headline: 'Valet Request Confirmed',
        description: 'We are assigning the next available valet at the entrance.',
        badgeLabel: 'Collection Requested',
        parkingStepIndex: 0,
        retrievalStepIndex: -1,
        canRequestRetrieval: false,
        showHandoverCode: false,
        isTerminal: false,
      };
    case 'COLLECTION_ASSIGNED':
      return {
        phase: 'collection',
        headline: 'Valet En Route to Entrance',
        description: 'Your valet is heading to the arrival lane to receive your vehicle.',
        badgeLabel: 'Valet Assigned',
        parkingStepIndex: 1,
        retrievalStepIndex: -1,
        canRequestRetrieval: false,
        showHandoverCode: false,
        isTerminal: false,
      };
    case 'RECEIVED':
      return {
        phase: 'collection',
        headline: 'Vehicle Received',
        description: 'Your vehicle has been checked in and is being prepared for parking.',
        badgeLabel: 'Vehicle Received',
        parkingStepIndex: 2,
        retrievalStepIndex: -1,
        canRequestRetrieval: false,
        showHandoverCode: false,
        isTerminal: false,
      };
    case 'PARKING_ASSIGNED':
      return {
        phase: 'collection',
        headline: 'Parking in Progress',
        description: 'Your valet is parking your vehicle in a monitored facility bay.',
        badgeLabel: 'Parking in Progress',
        parkingStepIndex: 3,
        retrievalStepIndex: -1,
        canRequestRetrieval: false,
        showHandoverCode: false,
        isTerminal: false,
      };
    case 'PARKED':
      return {
        phase: 'parked',
        headline: 'Vehicle Safely Parked',
        description: 'Your vehicle is secure. Request retrieval whenever you are ready to depart.',
        badgeLabel: 'Safely Parked',
        parkingStepIndex: PARKING_STEPS.length,
        retrievalStepIndex: -1,
        canRequestRetrieval: true,
        showHandoverCode: false,
        isTerminal: false,
      };
    case 'RETRIEVAL_REQUESTED':
      return {
        phase: 'retrieval',
        headline: 'Retrieval Requested',
        description: 'Your departure request is queued for immediate valet dispatch.',
        badgeLabel: 'Retrieval Requested',
        parkingStepIndex: PARKING_STEPS.length,
        retrievalStepIndex: 0,
        canRequestRetrieval: false,
        showHandoverCode: false,
        isTerminal: false,
      };
    case 'RETRIEVAL_ASSIGNED':
      return {
        phase: 'retrieval',
        headline: 'Valet Dispatched for Retrieval',
        description: 'A valet has accepted your retrieval and is heading to your vehicle.',
        badgeLabel: 'Retrieval Assigned',
        parkingStepIndex: PARKING_STEPS.length,
        retrievalStepIndex: 1,
        canRequestRetrieval: false,
        showHandoverCode: false,
        isTerminal: false,
      };
    case 'RETRIEVING':
      return {
        phase: 'retrieval',
        headline: retrievalOnTheWay ? 'Vehicle Approaching Entrance' : 'Retrieval in Progress',
        description: retrievalOnTheWay
          ? 'Your vehicle is on the way to the main valet pickup desk.'
          : 'Your valet is bringing your vehicle from the parking facility.',
        badgeLabel: retrievalOnTheWay ? 'On the Way' : 'Retrieving',
        parkingStepIndex: PARKING_STEPS.length,
        retrievalStepIndex: retrievalOnTheWay ? 3 : 2,
        canRequestRetrieval: false,
        showHandoverCode: false,
        isTerminal: false,
      };
    case 'READY_FOR_PICKUP':
      return {
        phase: 'ready',
        headline: 'Vehicle Ready at Pickup Desk',
        description: 'Present your handover code to the valet staff to complete pickup.',
        badgeLabel: 'Vehicle Ready',
        parkingStepIndex: PARKING_STEPS.length,
        retrievalStepIndex: 4,
        canRequestRetrieval: false,
        showHandoverCode: true,
        isTerminal: false,
      };
    case 'COMPLETED':
      return {
        phase: 'completed',
        headline: 'Handover Completed',
        description: 'Your valet session is complete. Thank you for choosing ValetIQ.',
        badgeLabel: 'Completed',
        parkingStepIndex: PARKING_STEPS.length,
        retrievalStepIndex: RETRIEVAL_STEPS.length,
        canRequestRetrieval: false,
        showHandoverCode: false,
        isTerminal: true,
      };
    case 'CANCELLED':
      return {
        phase: 'cancelled',
        headline: 'Valet Request Cancelled',
        description: 'This valet pass has been cancelled. Contact the valet desk if you need assistance.',
        badgeLabel: 'Cancelled',
        parkingStepIndex: 0,
        retrievalStepIndex: -1,
        canRequestRetrieval: false,
        showHandoverCode: false,
        isTerminal: true,
      };
    default:
      return {
        phase: 'unknown',
        headline: 'Status Updating',
        description: 'Awaiting the latest update from the venue valet desk.',
        badgeLabel: 'Status Pending',
        parkingStepIndex: 0,
        retrievalStepIndex: -1,
        canRequestRetrieval: false,
        showHandoverCode: false,
        isTerminal: false,
      };
  }
}
