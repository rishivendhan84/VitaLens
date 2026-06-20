import { useMutation, useQuery } from '@tanstack/react-query';
import {
  billingService,
  type SubscriptionSummary,
} from '../services/billingService';

/** Query key for the current subscription summary. */
export const subscriptionQueryKey = ['subscription'] as const;

/**
 * Read the authenticated user's current subscription (tier, status, renewal).
 */
export function useSubscription() {
  return useQuery<SubscriptionSummary>({
    queryKey: subscriptionQueryKey,
    queryFn: () => billingService.getSubscription(),
  });
}

/**
 * Start a Stripe Checkout session and redirect the browser to the hosted
 * checkout page on success.
 */
export function useCheckout() {
  return useMutation<string, unknown, void>({
    mutationFn: () => billingService.createCheckout(),
    onSuccess: (url) => {
      window.location.href = url;
    },
  });
}

/**
 * Start a Stripe customer-portal session and redirect the browser to it on
 * success so the user can manage their subscription.
 */
export function usePortal() {
  return useMutation<string, unknown, void>({
    mutationFn: () => billingService.createPortal(),
    onSuccess: (url) => {
      window.location.href = url;
    },
  });
}
