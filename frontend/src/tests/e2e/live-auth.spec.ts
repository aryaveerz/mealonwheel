import { expect, test } from '@playwright/test';

/**
 * Live Supabase Auth browser smoke test.
 *
 * Run only when the frontend is configured with VITE_DEMO_MODE=false,
 * VITE_LIVE_DEMO_AUTH=false, and the backend is running with seeded auth users:
 *   PLAYWRIGHT_LIVE=true npx playwright test src/tests/e2e/live-auth.spec.ts
 */
test.describe('Live Supabase Auth login', () => {
  test.skip(process.env.PLAYWRIGHT_LIVE !== 'true', 'Set PLAYWRIGHT_LIVE=true to run.');

  test('seeded donor signs in through Supabase and reaches donor dashboard', async ({
    page,
  }) => {
    const errors: string[] = [];
    page.on('pageerror', (err) => errors.push(err.message));

    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto('/login');
    await page.locator('#auth-email').fill('donor@mealonwheel.demo');
    await page.locator('#auth-password').fill('MealOnWheel@2026');
    await page.getByRole('button', { name: /^Sign in$/i }).click();

    await expect(page).toHaveURL(/\/donor\/?$/, { timeout: 20000 });
    await expect(page.getByRole('alert')).toHaveCount(0);
    const token = await page.evaluate(() =>
      window.localStorage.getItem('rf-supabase-access-token')
    );
    expect(token).toBeTruthy();
    expect(errors).toEqual([]);
  });

  test('email OTP request opens the six-digit verification page', async ({ page }) => {
    const email = process.env.PLAYWRIGHT_OTP_EMAIL || 'weconnectconnect31@gmail.com';
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto('/login');
    await page.locator('#auth-email').fill(email);
    await page.getByRole('button', { name: /Email me a one-time code/i }).click();
    await expect(page).toHaveURL(/\/verify-otp\?email=/, { timeout: 20000 });
    await expect(page.getByRole('heading', { name: /Check your inbox/i })).toBeVisible();
    await expect(page.getByLabel(/Digit \d/)).toHaveCount(6);
    await expect(page.getByRole('button', { name: /Verify and continue/i })).toBeDisabled();
  });

  test('seeded admin signs in through Supabase and reaches admin console', async ({
    page,
  }) => {
    const errors: string[] = [];
    page.on('pageerror', (err) => errors.push(err.message));

    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto('/admin/login');
    await page.locator('#admin-email').fill('admin@mealonwheel.demo');
    await page.locator('#admin-password').fill('MealOnWheel@2026');
    await page.getByRole('button', { name: /Sign in to admin panel/i }).click();

    await expect(page).toHaveURL(/\/admin\/?$/, { timeout: 20000 });
    await expect(page.getByRole('alert')).toHaveCount(0);
    const token = await page.evaluate(() =>
      window.localStorage.getItem('rf-supabase-access-token')
    );
    expect(token).toBeTruthy();
    expect(errors).toEqual([]);
  });
});
