// Central copy catalog for all MealOnWheel interface text.
// Strict policy: zero emojis, zero AI gimmick symbols, no overclaiming safety certification.

export const COPY = {
  brand: {
    name: 'MealOnWheel',
    tagline: 'Surplus food. Smarter recovery. Clear outcomes.',
    oneLine:
      'MealOnWheel connects surplus-food donors with verified NGOs / recovery organisations, helps coordinate cold-chain-safe collection, and keeps a clear record of each donation’s progress.',
    expanded:
      'Report eligible surplus food, discover suitable nearby NGOs, split quantities across recipients and follow each handover through to the distribution report.',
    positioning:
      'An AI-assisted food recovery coordination platform for donors and NGOs / recovery organisations, built around quantity-aware split allocation, thermal compatibility, operational traceability and donor-visible outcomes.',
  },
  landing: {
    trustBadge: 'Built for FSSAI-informed surplus recovery',
    heroHeading: 'Turn surplus food into a coordinated recovery.',
    heroSubhead:
      'Share eligible surplus with verified NGOs / recovery organisations that match your food’s thermal state and quantity. Track offers, collection and distribution reports in one place.',
    ctaPrimary: 'Report surplus food',
    ctaSecondary: 'Join as an NGO / recovery organisation',
    ctaTertiary: 'Try interactive demo',
    dispatchPreview: {
      title: 'Live Dispatch Preview · Synthetic Batch RF-DEMO-0001',
      itemsSummary:
        '150 servings Vegetable Rice + 100 servings Dal · HOT_HOLDING 68.0°C · 50 Chilled Trays 4.2°C',
      splitSummary:
        'Split across 4 verified recipients: Sahyog (100) · Udaan (100) · Seva (50) · Jaipur Fridge (50)',
      timelineLabel: 'Offered -> Accepted -> Collected -> Received -> Reported',
    },
    trustStrip: [
      {
        title: 'Human-confirmed AI intake',
        text: 'Natural-language notes draft the form, but a person must confirm every safety and time field.',
      },
      {
        title: 'FSSAI thermal & time-window matching',
        text: 'Matches hot-held, chilled, frozen, or ambient food against verified NGO storage and safe consumption cutoffs.',
      },
      {
        title: 'Tri-partite NGO capacity',
        text: 'Separates NGO capacity, current demand, and minimum viable pickup so offers are practical.',
      },
      {
        title: 'Separated chain-of-custody',
        text: 'Records offered, accepted, collected, received, and NGO-reported distributed as distinct milestones.',
      },
    ],
    roleSwitcher: {
      donor: {
        label: 'For Donors',
        cta: 'Report surplus food',
        steps: [
          'Describe or enter surplus items, unit, thermal regime, and kitchen safe cutoff.',
          'Review AI-drafted fields and confirm unserved, uncontaminated safety declaration.',
          'Split across matched NGOs and fridges, then track 6-digit handover PIN and distribution report.',
        ],
      },
      ngo: {
        label: 'For NGOs',
        cta: 'Join as an NGO',
        steps: [
          'Maintain live demand, available intake capacity, storage capability, and minimum pickup.',
          'Accept full allocations, propose partial amendments, or decline with a structured reason.',
          'Verify donor handover PIN/QR, log 5-stage custody temperatures, and submit distribution reports.',
        ],
      },
      admin: {
        label: 'For Operations Admin',
        cta: 'Explore Admin Console',
        steps: [
          'Verify NGO_SHELTER and COMMUNITY_FRIDGE applications against document checklists.',
          'Monitor P0/P1/P2 SLA exceptions, cold-chain excursions, and recall quarantine freezes.',
          'Review distribution evidence separately and audit every actor transition in append-only logs.',
        ],
      },
    },
    competitorStrip: [
      {
        title: 'vs. WhatsApp / Direct Calls',
        text: 'No blind group blasts. MealOnWheel checks live NGO capacity, thermal storage, and minimum pickup before sending an offer—and logs every handover.',
      },
      {
        title: 'vs. Consumer Surplus Apps',
        text: 'Built for large-batch B2B banquet and caterer recovery to verified NGOs, not individual consumer discount bags.',
      },
      {
        title: 'vs. Single-NGO Networks',
        text: 'When one NGO is full, MealOnWheel atomically splits a 300-serving surplus across multiple verified NGOs and community fridges in one workflow.',
      },
    ],
    faq: [
      {
        question: 'Does MealOnWheel certify food as safe?',
        answer:
          'No. MealOnWheel records preparation time, storage method, and measured temperatures provided by the food operator. It does not inspect or certify food safety.',
      },
      {
        question: 'Can I split a large donation across multiple NGOs?',
        answer:
          'Yes. You can allocate items across several verified NGOs and community fridges at once, respecting each recipient’s capacity, thermal capability, and minimum accepted quantity.',
      },
      {
        question: 'What happens if an NGO declines or misses a pickup?',
        answer:
          'Declined or expired offers release their reserved capacity immediately so you can reallocate to another matched recipient, or escalate to Operations Admin.',
      },
      {
        question: 'Why are donor contacts and exact pickup addresses hidden initially?',
        answer:
          'Privacy by default: recipient offers expose only coarse locality and approximate distance while OFFERED. Exact street address and authorised contacts unlock only after ACCEPTED.',
      },
    ],
  },
  home: {
    nav: {
      why: 'Why',
      howItWorks: 'How it works',
      impact: 'Impact',
      india: 'India',
      signIn: 'Sign in',
      signUp: 'Sign up',
    },
    hero: {
      eyebrow: 'Surplus food recovery',
      headingLine1: 'Good food deserves',
      headingLine2: 'a second table.',
      subhead:
        'MealOnWheel connects kitchens, hotels and event halls with verified local NGOs and community fridges, so surplus meals reach people instead of going to waste.',
      ctaPrimary: 'Share surplus food',
      ctaSecondary: 'Join as an NGO',
      signInPrompt: 'Already have an account?',
      scrollHint: 'Scroll to see how a meal travels',
    },
    why: {
      eyebrow: 'Why we are building this',
      heading: 'Food is wasted in the same city where people sleep hungry.',
      lead:
        'Every day, kitchens finish service with food that is safe, unserved and still good. At the same time, shelters and families nearby do not have enough. The gap is rarely kindness. It is coordination.',
      paragraphs: [
        'Caterers, hotels, banquet halls and cafeterias often do not know who can accept fresh surplus at short notice. NGOs do not know where to find it. Phone calls are missed, food cools down, and a good meal goes into the bin.',
        'MealOnWheel closes that gap with one simple place to report surplus, find verified recipients, plan the pickup and record every handover. The aim is not charity. The aim is a reliable system that works every time a kitchen has extra food.',
      ],
      pillars: [
        { title: 'Less waste', text: 'Good meals reach a plate instead of a landfill.' },
        {
          title: 'More dignity',
          text: 'Fresh, safe food goes to people who need it, through verified local partners.',
        },
        {
          title: 'Clear proof',
          text: 'Every share has a record: who gave it, who received it, and when.',
        },
      ],
    },
    india: {
      eyebrow: 'The picture in India',
      heading: 'A country that grows enough food, and still goes hungry.',
      lead:
        'India produces more food than it consumes. Yet hunger and waste live side by side. These public figures show the size of the problem we want to help solve.',
      stats: [
        {
          value: '78.2 million tonnes',
          label: 'of household food is wasted in India every year.',
          source: 'UNEP Food Waste Index 2024',
        },
        {
          value: '55 kg',
          label: 'of food is thrown away by each person in India every year, on average.',
          source: 'UNEP Food Waste Index 2024',
        },
        {
          value: '377 million people',
          label: 'could be fed with the food Indian households waste each year, by one estimate.',
          source: 'WRI India, 2024',
        },
        {
          value: '194.6 million people',
          label: 'in India faced undernourishment, the largest number in the world.',
          source: 'FAO, State of Food Security and Nutrition in the World 2024',
        },
        {
          value: '105 of 127',
          label: 'is where India ranks on the Global Hunger Index 2024, with a score of 27.3 (serious).',
          source: 'Concern Worldwide and Welthungerhilfe',
        },
        {
          value: '8 to 10 percent',
          label: 'of global greenhouse gas emissions come from food that is lost or wasted.',
          source: 'UNEP',
        },
      ],
      note:
        'Figures are from public reports and may be updated by their publishers. MealOnWheel does not claim to solve hunger alone. We help good food move faster to the people and places that can use it.',
    },
    how: {
      eyebrow: 'How MealOnWheel works',
      heading: 'From surplus to a shared meal, in four clear steps.',
      lead:
        'A simple flow for the donor, the recipient and the collector. Every step leaves a record.',
      steps: [
        {
          number: '01',
          title: 'Report the surplus',
          text: 'A kitchen tells us what is left over: prepared meals, dry items or chilled trays, with the quantity and how long it has been stored.',
        },
        {
          number: '02',
          title: 'Confirm it is safe',
          text: 'The donor confirms the food was never served or contaminated, and records preparation time, storage type and a safe use-by cutoff.',
        },
        {
          number: '03',
          title: 'Match and split',
          text: 'We match the food with verified NGOs and community fridges nearby, based on storage capacity, thermal needs and pickup time. One large batch can be split across several recipients.',
        },
        {
          number: '04',
          title: 'Collect and hand over',
          text: 'A collector picks up the food within the safe window, confirms the handover with a PIN, and the recipient logs the receipt and shares a distribution report.',
        },
      ],
      rolesEyebrow: 'Built for everyone in the chain',
      rolesHeading: 'One platform, three roles.',
      roles: [
        {
          title: 'For donors',
          text: 'Restaurants, hotels, banquet halls, cafeterias and families can report surplus in minutes. You choose verified recipients and see when the food reaches them.',
        },
        {
          title: 'For NGOs and community fridges',
          text: 'Verified shelters, kitchens and fridges can set their daily capacity, receive offers that fit their storage and demand, and record how the food was used.',
        },
        {
          title: 'For volunteers and collectors',
          text: 'Collectors get a clear pickup route, a safe time window and a simple handover check, so every trip is short and accountable.',
        },
      ],
    },
    impact: {
      eyebrow: 'Who benefits',
      heading: 'A shared meal changes more than one day.',
      lead:
        'The first benefit is obvious: someone eats today. The quieter benefits reach families, kitchens and whole neighbourhoods.',
      audienceEyebrow: 'People at the table',
      audiences: [
        {
          title: 'Children and families',
          text: 'A hot, safe meal reaches children and parents who may otherwise sleep hungry. Regular food support helps children stay in school and in better health.',
        },
        {
          title: 'Shelters and community kitchens',
          text: 'NGOs spend less time searching for food and more time serving it. Reliable surplus lets them plan meals and accept more people.',
        },
        {
          title: 'Community fridges',
          text: 'Neighbourhood fridges stay stocked with fresh food that anyone in need can take with dignity, at any hour.',
        },
        {
          title: 'Food donors',
          text: 'Restaurants, hotels and caterers cut waste bills and turn unsold surplus into a useful community service with a clear record.',
        },
        {
          title: 'Volunteers',
          text: 'One pickup can carry dozens or hundreds of meals. Volunteers see the direct result of an hour of their time.',
        },
      ],
      societyEyebrow: 'A wider effect on society',
      societyPoints: [
        {
          title: 'Less pressure on landfills',
          text: 'Food waste that decomposes in landfills releases methane. Moving good food to people first avoids that waste.',
        },
        {
          title: 'Better use of public resources',
          text: 'When surplus food is recovered, the water, land, fuel and labour used to grow it do not go to waste.',
        },
        {
          title: 'Trust between neighbours',
          text: 'Verified recipients and open handover records let donors and NGOs work together with confidence.',
        },
        {
          title: 'Data that shows what works',
          text: 'Each rescue is recorded. Over time, cities can see where surplus appears and where need is highest.',
        },
      ],
      note:
        'MealOnWheel records the food that is shared through the platform. We do not certify food safety or promise fixed outcomes. Every food operator stays responsible for safe handling.',
    },
    essentials: {
      eyebrow: 'The essentials we do not compromise on',
      heading: 'Safety first. Then speed.',
      lead:
        'Food rescue only works when the food is safe and the handover is clear. These rules sit at the centre of the product.',
      items: [
        {
          title: 'Verified recipients',
          text: 'Every NGO shelter and community fridge is checked by the MealOnWheel operations team before it can receive food.',
        },
        {
          title: 'Thermal care',
          text: 'Hot food stays hot, cold food stays cold. Each offer lists the storage type and temperature so recipients know what they can accept.',
        },
        {
          title: 'Safe time windows',
          text: 'Every batch has a clear use-by cutoff. If a pickup cannot happen in time, the offer is closed instead of risking someone’s health.',
        },
        {
          title: 'Unserved food only',
          text: 'Food that has been served, returned from plates or exposed to contamination does not go through the donation flow.',
        },
        {
          title: 'Clear handover records',
          text: 'A handover PIN, receipt and distribution report keep every step traceable from kitchen to plate.',
        },
        {
          title: 'No overclaiming',
          text: 'MealOnWheel records the information shared by donors and recipients. We do not replace food safety laws or lab tests.',
        },
      ],
    },
    solve: {
      eyebrow: 'How food waste can be solved',
      heading: 'Waste is not one big problem. It is many small moments.',
      lead:
        'Most surplus food is not lost because no one cares. It is lost because no one has a plan for the next hour. These are the habits and tools that make a difference.',
      points: [
        {
          number: '01',
          title: 'Plan portions better',
          text: 'Track what is left at the end of each service. Small changes in preparation reduce waste at the source.',
        },
        {
          number: '02',
          title: 'Decide early, not at closing time',
          text: 'The sooner a kitchen knows it has surplus, the more time there is to find a recipient while the food is still safe.',
        },
        {
          number: '03',
          title: 'Match to real capacity',
          text: 'A single NGO cannot always take 300 meals. Splitting the batch across several verified recipients gets more food to people before the cutoff.',
        },
        {
          number: '04',
          title: 'Keep the cold chain and hot holding',
          text: 'Hot food stays in hot holding. Chilled food stays cold. Good handling is what turns surplus into a safe meal.',
        },
        {
          number: '05',
          title: 'Record every handover',
          text: 'Clear records build trust, settle doubts and show donors and supporters the real result of their effort.',
        },
        {
          number: '06',
          title: 'Make sharing a habit',
          text: 'When recovery becomes as normal as recycling, every kitchen becomes part of the solution.',
        },
      ],
    },
    closing: {
      eyebrow: 'Be part of the next meal',
      heading: 'A little less waste.',
      headingAccent: 'A little more care.',
      text: 'Join as a donor, NGO, community fridge or volunteer. Share this page with a kitchen or shelter that should know about MealOnWheel.',
      cta: 'Create an account',
      ctaSecondary: 'Join as an NGO',
      shareEyebrow: 'Share the mission',
      shareWhatsApp: 'WhatsApp',
      shareLinkedIn: 'LinkedIn',
      shareCopy: 'Copy link',
      shareCopied: 'Link copied',
    },
    footer: {
      tagline: 'Surplus food, shared nearby.',
      mission:
        'MealOnWheel is a food recovery coordination platform for donors, verified NGOs and community fridges. It is being built to help good food reach people who need it.',
      contactLabel: 'Contact',
      contactEmail: 'hello@mealonwheel.in',
      links: [
        { label: 'Sign in', to: '/login' },
        { label: 'Create account', to: '/signup' },
        { label: 'For donors', to: '/donor' },
        { label: 'For NGOs', to: '/recipient' },
      ],
      disclaimer:
        'MealOnWheel is a coordination tool. It records food safety information shared by food operators and does not certify food as safe.',
    },
  },
  auth: {
    heading: 'Welcome to MealOnWheel',
    helper: 'Enter your email to receive a secure sign-in code or link.',
    demoBanner:
      'Demo Mode active — using synthetic Jaipur venue & NGO data. Switch roles anytime from the top bar.',
    brandText:
      'Sign in to report surplus, receive offers or track a handover. New here? Create an account in less than a minute.',
    sideStat: '78.2 million tonnes of food is wasted in Indian homes every year.',
    sideStatSource: 'UNEP Food Waste Index 2024',
    backHome: 'Back to home',
    localNote:
      'Front-end preview: your account is saved only in this browser until the backend is connected.',
    login: {
      eyebrow: 'Sign in',
      heading: 'Welcome back.',
      helper: 'Use the email and password you signed up with on this device.',
      email: 'Email address',
      emailPlaceholder: 'you@example.com',
      password: 'Password',
      passwordPlaceholder: 'Your password',
      submit: 'Sign in',
      noAccount: 'New to MealOnWheel?',
      switchLink: 'Create an account',
    },
    signup: {
      eyebrow: 'Create account',
      heading: 'Join the table.',
      helper:
        'Choose how you want to help. You can add your organisation details in the next step.',
      name: 'Full name',
      namePlaceholder: 'Your name',
      email: 'Email address',
      emailPlaceholder: 'you@example.com',
      password: 'Password',
      passwordPlaceholder: 'At least 6 characters',
      confirm: 'Confirm password',
      confirmPlaceholder: 'Repeat your password',
      roleLabel: 'I want to',
      roles: [
        {
          value: 'DONOR',
          title: 'Share surplus food',
          text: 'Kitchen, hotel, banquet hall, cafeteria or home.',
        },
        {
          value: 'NGO',
          title: 'Receive food as an NGO',
          text: 'Shelter, community kitchen or neighbourhood fridge.',
        },
      ],
      submit: 'Create account',
      haveAccount: 'Already have an account?',
      switchLink: 'Sign in',
    },
    errors: {
      email: 'Enter a valid email address.',
      passwordShort: 'Use a password with at least 6 characters.',
      passwordMismatch: 'The two passwords do not match.',
      name: 'Enter your name.',
      accountExists: 'An account with this email already exists on this device. Sign in instead.',
      noAccount: 'No account found for this email on this device. Create an account first.',
      wrongPassword: 'The password does not match this account.',
    },
    signedIn: 'Signed in.',
    signedUp: 'Account created.',
  },
  safety: {
    intro: 'Report food that is safe, unused and has not been served to customers.',
    servedQuestion: 'Has this food been served, returned from plates, or exposed to contamination?',
    servedWarning:
      'This food cannot continue through the standard surplus-food donation flow. Please follow your food-waste and safety procedure.',
    unknownCondition:
      'You have marked the food condition as unknown. We need a person to review this before it can be offered.',
    storageHelper: 'Tell us how the food has been held since preparation. Do not guess if you are unsure.',
    temperatureHelper: 'Enter a measured reading only. Leave blank or mark UNAVAILABLE if it was not measured.',
    deadlineHelper: 'Enter the cutoff time set by your kitchen or food operator.',
    confirmation:
      'I confirm that the information above is accurate to the best of my knowledge and that the food has not been served to customers.',
    safetyNote: 'MealOnWheel records the information provided. It does not certify food as safe.',
  },
  aiIntake: {
    heading: 'Describe the surplus food',
    helper: 'You can type naturally. We will draft the form, then ask you to review every detail.',
    processing: 'Organising your details...',
    draftReady: 'We have prepared a draft. Please check every detail before submitting.',
    chip: 'Extracted from your note — please confirm',
    unavailable: 'Assisted entry is temporarily unavailable. You can continue with the manual form.',
  },
  matching: {
    heading: 'Verified recipients that may be able to receive this food',
    explanation:
      'These results are based on verification status, food and thermal compatibility, time-window feasibility (T_total), and reported capacity.',
    noMatch: 'No verified recipient currently meets all matching and time-feasibility conditions.',
    staleTooltip: 'Availability needs confirmation before this recipient can be recommended.',
    aiSummaryTitle: 'Matching Explanation (AI-assisted summary)',
    aiSummaryDisclaimer:
      'AI-assisted summary — deterministic rules govern all eligibility and capacity locks.',
  },
  handover: {
    donorPinPrompt: 'Show this 6-digit handover PIN or QR code to the collector at pickup',
    collectorPinPrompt: 'Enter the 6-digit donor handover PIN to confirm collection.',
    offlineBanner: 'Saved locally — will sync when online',
    receiptPrompt:
      'Enter the quantity actually received. Do not copy the offered quantity unless it matches.',
  },
  empty: {
    donor: 'No donations yet. Start by reporting eligible surplus food.',
    ngoOffers: 'No offers are waiting for your NGO.',
    loadError: 'We could not load this record. Refresh the page or return to your dashboard.',
    draftSaved: 'Your changes were saved locally. Review and submit when ready.',
    sessionExpired: 'Your session has expired. Sign in again to continue.',
  },
} as const;
