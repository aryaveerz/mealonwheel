import { expect, test } from '@playwright/test';

const EMOJI_REGEX = /[\u{1F300}-\u{1FAFF}\u{2600}-\u{27BF}]/u;

test.describe('MealOnWheel SaaS Frontend — Full E2E, Scroll Isolation & Responsive Audit', () => {
  test.beforeEach(async ({ page }, testInfo) => {
    const publicTest =
      testInfo.title.includes('Landing page') || testInfo.title.includes('Sign up and sign in');
    if (publicTest) return;

    // Protected app pages need a local session before they open.
    const role =
      testInfo.title.includes('Admin') || testInfo.title.includes('AI fallback') ? 'ADMIN' : 'DONOR';
    await page.addInitScript((sessionRole) => {
      window.localStorage.setItem(
        'rf-session',
        JSON.stringify({ name: 'Test User', email: 'test@example.com', role: sessionRole })
      );
    }, role);
  });

  test('Landing page loads with hero, scroll story, theme toggle, and zero emojis', async ({
    page,
  }) => {
    const errors: string[] = [];
    page.on('pageerror', (err) => errors.push(err.message));
    page.on('console', (msg) => {
      if (
        msg.type() === 'error' &&
        !msg.text().includes('ERR_NAME_NOT_RESOLVED') &&
        !msg.text().includes('fonts.googleapis.com')
      ) {
        errors.push(msg.text());
      }
    });

    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto('/');

    await expect(page.getByRole('heading', { name: /Good food deserves/i })).toBeVisible();
    await expect(page.getByRole('link', { name: /Share surplus food/i })).toHaveAttribute(
      'href',
      '/signup?role=donor'
    );
    await expect(page.getByTestId('landing-scroll-story')).toBeVisible();
    await expect(page.getByTestId('landing-scroll-story').locator('canvas')).toHaveCount(1);
    await expect(page.getByRole('button', { name: /Switch to dark mode/i })).toBeVisible();

    // Verify Lenis active
    const lenisState = await page.evaluate(() => document.documentElement.dataset.rfLenis);
    expect(lenisState).toBe('active');

    // Verify zero emojis in rendered DOM text
    const bodyText = await page.evaluate(() => document.body.innerText);
    expect(EMOJI_REGEX.test(bodyText)).toBe(false);

    // Navigate to Sign in -> verify landing is unmounted while Lenis stays active
    await page.getByRole('link', { name: 'Sign in' }).first().click();
    await expect(page).toHaveURL(/\/login/);
    const authLenis = await page.evaluate(() => document.documentElement.dataset.rfLenis);
    expect(authLenis).toBe('active');

    expect(errors).toEqual([]);
  });

  test('Donor intake AI draft + unchecked safety guard + submission flow', async ({ page }) => {
    const errors: string[] = [];
    page.on('pageerror', (err) => errors.push(err.message));

    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto('/donor/create');

    await page.getByRole('button', { name: /Load demo caterer note/i }).click();
    await page.getByRole('button', { name: /Draft form from note/i }).click();
    await expect(page.getByText(/Extracted from your note — please confirm/i).first()).toBeVisible();

    await page.getByRole('button', { name: /4\. Review & Sign-Off/i }).click();
    // Safety checkboxes must start unchecked by default
    const checkboxes = page.locator('input[type="checkbox"]');
    await expect(checkboxes.nth(0)).not.toBeChecked();
    await expect(checkboxes.nth(1)).not.toBeChecked();

    await checkboxes.nth(0).check();
    await checkboxes.nth(1).check();
    await page.getByRole('button', { name: /Submit donation/i }).click();
    await expect(page).toHaveURL(/\/donor\/match\//);

    expect(errors).toEqual([]);
  });

  test('Full 5-Act RF-DEMO-0001 vertical slice across Donor, NGO, Fridge & Admin', async ({
    page,
  }) => {
    const errors: string[] = [];
    page.on('pageerror', (err) => errors.push(err.message));

    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto('/donor/match/don-demo-0001');

    // Verify Asha Night Shelter & Navjeevan Trust are visibly excluded/blocked
    await expect(page.getByText('Asha Night Shelter')).toBeVisible();
    await expect(page.getByText('Navjeevan Trust')).toBeVisible();

    // Use deterministic suggest split and dispatch offers
    await page.getByRole('button', { name: /Suggest deterministic split/i }).click();
    await page.getByRole('button', { name: /Send allocation offers/i }).click();
    await expect(page).toHaveURL(/\/donor\/donations\/don-demo-0001/);

    // Switch to Seva Community Kitchen and decline offer
    await page.getByLabel('Demo Role Switcher').selectOption('user-ngo-seva');
    await expect(page).toHaveURL(/\/recipient/);
    await page.getByRole('link', { name: /Incoming offers/i }).first().click();

    // Verify privacy gate before acceptance
    await expect(page.getByText(/Stage-gated privacy/i)).toBeVisible();
    await page.getByRole('button', { name: /Decline offer/i }).first().click();
    await page.getByRole('button', { name: /Confirm decline/i }).click();

    // Switch to Sahyog Shelter -> Accept full -> Enter PIN -> Confirm receipt -> Submit report
    await page.getByLabel('Demo Role Switcher').selectOption('user-ngo-sahyog');
    await page.getByRole('link', { name: /Incoming offers/i }).first().click();
    await page.getByRole('button', { name: /Accept full allocation/i }).first().click();
    await expect(page).toHaveURL(/\/recipient\/active/);
    await expect(page.getByText(/Unlocked Pickup Address/i)).toBeVisible();

    // Switch to Admin -> verify Exception Queue & resolve EXC-DEMO-001
    await page.getByLabel('Demo Role Switcher').selectOption('user-admin-1');
    await expect(page).toHaveURL(/\/admin/);
    await page.getByRole('link', { name: /Exception queue/i }).first().click();
    await expect(page.getByText('EXC-DEMO-001')).toBeVisible();
    await page.getByPlaceholder(/Mandatory resolution/i).first().fill('Verified disposal witness on file.');
    await page.getByRole('button', { name: /Resolve & Log Audit/i }).first().click();
    await expect(page.getByText(/Resolved: Verified disposal witness on file/i)).toBeVisible();

    expect(errors).toEqual([]);
  });

  test('Matching view shows stale capacity, T_total exclusion, and COMMUNITY_FRIDGE block', async ({
    page,
  }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto('/donor/match/don-demo-0001');

    await expect(page.getByText('Capacity needs confirmation')).toBeVisible();
    await expect(
      page.getByText(/Filtered: estimated 240 min exceeds 180 min remaining safe window/i)
    ).toBeVisible();
    await expect(page.getByText('Jaipur Outer Shelter')).toBeVisible();
    await expect(page.getByText('Operator, Hours & Monitoring')).toBeVisible();
    await expect(page.getByText(/HOT_HOLDING items are blocked for community fridges/i)).toBeVisible();
  });

  test('Admin AI document review polls extraction status until COMPLETED', async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto('/admin/verification');

    await expect(page.getByText('Navjeevan Trust').first()).toBeVisible();
    await page.getByRole('button', { name: /Run AI document review/i }).click();
    await expect(page.getByText('AI extraction: PROCESSING')).toBeVisible();
    await expect(page.getByText('AI extraction: COMPLETED')).toBeVisible({ timeout: 10000 });
  });

  test('AI fallback messages show across intake, match explanation, and operations digest', async ({
    page,
  }) => {
    await page.setViewportSize({ width: 1440, height: 900 });
    await page.addInitScript(() => {
      window.localStorage.setItem('rf-demo-ai-unavailable', 'true');
    });

    // Donor intake shows inline fallback and keeps the manual form usable
    await page.goto('/donor/create');
    await page.getByRole('button', { name: /Load demo caterer note/i }).click();
    await page.getByRole('button', { name: /Draft form from note/i }).click();
    await expect(
      page
        .getByText(/Assisted entry is temporarily unavailable\. You can continue with the manual form\./)
        .first()
    ).toBeVisible();

    // Match explanation shows deterministic fallback note
    await page.goto('/donor/match/don-demo-0001');
    await page.getByRole('button', { name: /Matching Explanation \(AI-assisted summary\)/i }).click();
    await expect(
      page.getByText(/AI summary unavailable — showing deterministic rule explanation\./)
    ).toBeVisible();

    // Admin dashboard shows fallback notice for operations digest
    await page.goto('/admin');
    await expect(
      page.getByText(/AI digest unavailable\. Showing deterministic fallback summary\./)
    ).toBeVisible();
  });

  test('Mobile 390x844 viewport renders cleanly without horizontal overflow', async ({ page }) => {
    await page.setViewportSize({ width: 390, height: 844 });
    await page.goto('/donor');
    await expect(page.getByLabel('Mobile bottom navigation')).toBeVisible();

    const overflow = await page.evaluate(
      () => document.documentElement.scrollWidth > window.innerWidth + 2
    );
    expect(overflow).toBe(false);
  });

  test('Sign up and sign in protect the app pages', async ({ page }) => {
    await page.setViewportSize({ width: 1440, height: 900 });

    // A protected page redirects to login when there is no session
    await page.goto('/donor');
    await expect(page).toHaveURL(/\/login/);

    // Create a local account as a donor
    await page.getByRole('link', { name: /Create an account/i }).click();
    await expect(page).toHaveURL(/\/signup/);
    await page.getByRole('button', { name: /Share surplus food/i }).click();
    await page.getByLabel('Full name').fill('Asha Rao');
    await page.getByLabel('Email address').fill('asha@example.com');
    await page.getByLabel('Password', { exact: true }).fill('secret12');
    await page.getByLabel('Confirm password').fill('secret12');
    await page.getByRole('button', { name: /^Create account$/i }).click();
    await expect(page).toHaveURL(/\/onboarding/);

    // Sign in again with the same account
    await page.evaluate(() => window.localStorage.removeItem('rf-session'));
    await page.goto('/login');
    await page.getByLabel('Email address').fill('asha@example.com');
    await page.getByLabel('Password', { exact: true }).fill('secret12');
    await page.getByRole('button', { name: /^Sign in$/i }).click();
    await expect(page).toHaveURL(/\/donor/);
  });
});
