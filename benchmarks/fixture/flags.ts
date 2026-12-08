import { flag } from '@vercel/flags/next';

export const showNewCheckout = flag({
  key: 'new-checkout',
  decide() {
    return Math.random() > 0.5;
  },
});

export function readClientSecret() {
  return process.env.FLAGS_SECRET;
}
