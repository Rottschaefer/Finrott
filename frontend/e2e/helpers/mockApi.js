const DEFAULT_TRANSACTIONS = [
  {
    id: 1,
    description: 'Almoço',
    amount: 45.5,
    category: 'Alimentos e bebidas',
    category_id: '11000000',
    date: '2026-12-10',
    is_a_fixed_transaction: false,
  },
  {
    id: 2,
    description: 'Uber Centro',
    amount: 35.0,
    category: 'Transporte',
    category_id: '19000000',
    date: '2026-12-12',
    is_a_fixed_transaction: false,
  },
];

const DEFAULT_FIXED_TRANSACTIONS = [
  {
    id: 101,
    series_id: 'series-101',
    description: 'Aluguel',
    amount: 1500.0,
    category: 'Aluguel',
    category_id: '17010000',
    date: '2026-12-05',
    effective_from: '2026-12-01',
    effective_until: null,
    is_a_fixed_transaction: true,
  },
];

const DEFAULT_ACCOUNTS = [
  {
    id: 1,
    bank_name: 'Nubank',
    balance: 2450.75,
    primary_color: '820AD1',
  },
];

const DEFAULT_USER = {
  id: 1,
  name: 'Usuário Teste',
  email: 'teste@finrott.com',
  token: 'e2e-jwt-token',
};

const CORS_HEADERS = {
  'access-control-allow-origin': '*',
  'access-control-allow-methods': 'GET, POST, PUT, PATCH, DELETE, OPTIONS',
  'access-control-allow-headers': 'Authorization, Content-Type',
};

function cloneItems(items) {
  return items.map((item) => ({ ...item }));
}

function matchesMonthYear(dateStr, monthParam, yearParam) {
  if (!monthParam || !yearParam) return true;
  if (!dateStr) return true;
  const datePart = String(dateStr).split('T')[0];
  const parts = datePart.split('-');
  if (parts.length < 2) return true;
  const txYear = Number(parts[0]);
  const txMonth = Number(parts[1]);
  return txYear === Number(yearParam) && txMonth === Number(monthParam);
}

function toMonthKey(value) {
  if (!value) return null;
  const match = String(value).match(/^(\d{4})-(\d{2})/);
  if (!match) return null;
  return `${match[1]}-${match[2]}`;
}

function shiftMonthKey(monthKey, delta) {
  const [yStr, mStr] = monthKey.split('-');
  let y = Number(yStr);
  let m = Number(mStr) + delta;
  if (m > 12) {
    m = 1;
    y += 1;
  } else if (m < 1) {
    m = 12;
    y -= 1;
  }
  return `${y}-${String(m).padStart(2, '0')}`;
}

function monthKeyToDate(monthKey) {
  return monthKey ? `${monthKey}-01` : null;
}

function isFixedActiveInMonth(item, monthParam, yearParam) {
  if (!monthParam || !yearParam) return true;
  const target = `${String(Number(yearParam))}-${String(Number(monthParam)).padStart(2, '0')}`;
  const start = toMonthKey(item.effective_from);
  const end = toMonthKey(item.effective_until);
  const startsOk = !start || start <= target;
  const endsOk = !end || end >= target;
  return startsOk && endsOk;
}

function computeAmountsPerCategory(transactions, monthParam, yearParam) {
  const byCategory = new Map();
  for (const tx of transactions) {
    if (!matchesMonthYear(tx.date, monthParam, yearParam)) continue;
    const categoryId = String(tx.category_id || 'outros');
    const category = tx.category || 'Outros';
    const existing = byCategory.get(categoryId);
    const amount = Number(tx.amount) || 0;
    if (existing) {
      existing.total_amount += amount;
    } else {
      byCategory.set(categoryId, {
        category_id: categoryId,
        category,
        total_amount: amount,
      });
    }
  }
  return Array.from(byCategory.values());
}

export async function setupMockApi(page, initialState = {}) {
  const isEmpty = Boolean(initialState.empty);
  const hasCustomTransactions = Array.isArray(initialState.transactions);

  const state = {
    user: {
      ...DEFAULT_USER,
      ...(initialState.user || {}),
    },
    transactions: hasCustomTransactions
      ? cloneItems(initialState.transactions)
      : isEmpty
        ? []
        : cloneItems(DEFAULT_TRANSACTIONS),
    fixedTransactions: Array.isArray(initialState.fixedTransactions)
      ? cloneItems(initialState.fixedTransactions)
      : isEmpty
        ? []
        : cloneItems(DEFAULT_FIXED_TRANSACTIONS),
    accounts: Array.isArray(initialState.accounts)
      ? cloneItems(initialState.accounts)
      : isEmpty
        ? []
        : cloneItems(DEFAULT_ACCOUNTS),
    nextId: initialState.nextId || 1000,
  };

  let defaultFixturesAligned = hasCustomTransactions || isEmpty;

  const alignDefaultFixturesToMonthYear = (monthParam, yearParam) => {
    if (defaultFixturesAligned || !monthParam || !yearParam) return;
    defaultFixturesAligned = true;
    const paddedMonth = String(Number(monthParam)).padStart(2, '0');
    const paddedYear = String(Number(yearParam));
    for (const tx of state.transactions) {
      if (tx.date) {
        const day = String(tx.date).split('T')[0].split('-')[2] || '10';
        tx.date = `${paddedYear}-${paddedMonth}-${day}`;
      }
    }
    for (const ftx of state.fixedTransactions) {
      if (ftx.date) {
        const day = String(ftx.date).split('T')[0].split('-')[2] || '05';
        ftx.date = `${paddedYear}-${paddedMonth}-${day}`;
      }
      ftx.effective_from = `${paddedYear}-${paddedMonth}-01`;
    }
  };

  await page.route('https://fonts.googleapis.com/**', (route) =>
    route.fulfill({ status: 200, contentType: 'text/css', body: '' })
  );
  await page.route('https://fonts.gstatic.com/**', (route) =>
    route.fulfill({ status: 200, contentType: 'font/woff2', body: '' })
  );

  const handleBackendRoute = async (route) => {
    const request = route.request();
    const method = request.method().toUpperCase();

    if (method === 'OPTIONS') {
      return route.fulfill({ status: 204, headers: CORS_HEADERS, body: '' });
    }

    const url = new URL(request.url());
    const rawPath = url.pathname;
    const path = rawPath.length > 1 ? rawPath.replace(/\/+$/, '') : rawPath;
    const monthParam = url.searchParams.get('month');
    const yearParam = url.searchParams.get('year');

    let payload = {};
    const postData = request.postData();
    if (postData) {
      try {
        payload = JSON.parse(postData);
      } catch {
        payload = {};
      }
    }

    const json = (status, data) =>
      route.fulfill({
        status,
        headers: {
          ...CORS_HEADERS,
          'content-type': 'application/json',
        },
        body: JSON.stringify(data),
      });

    if (method === 'POST' && path === '/auth/login') {
      return json(202, {
        id: state.user.id,
        name: state.user.name,
        email: payload.auth?.email || state.user.email,
        token: state.user.token,
      });
    }

    if (method === 'POST' && path === '/users') {
      const userPayload = payload.user || payload;
      state.user = {
        id: state.user.id,
        name: userPayload.name || state.user.name,
        email: userPayload.email || 'novo@finrott.com',
        token: state.user.token,
      };
      return json(201, {
        id: state.user.id,
        name: state.user.name,
        email: state.user.email,
        token: state.user.token,
      });
    }

    if (method === 'GET' && path === '/categories/transactions') {
      alignDefaultFixturesToMonthYear(monthParam, yearParam);
      return json(200, {
        amountsPerCategory: computeAmountsPerCategory(
          state.transactions,
          monthParam,
          yearParam
        ),
      });
    }

    if (method === 'GET' && path === '/categories/fixed_transactions') {
      alignDefaultFixturesToMonthYear(monthParam, yearParam);
      const totalAmount = state.fixedTransactions
        .filter((item) => isFixedActiveInMonth(item, monthParam, yearParam))
        .reduce((sum, item) => sum + (Number(item.amount) || 0), 0);
      return json(200, { total_amount: totalAmount });
    }

    if (method === 'GET' && path.startsWith('/categories/transactions/')) {
      alignDefaultFixturesToMonthYear(monthParam, yearParam);
      const categoryId = decodeURIComponent(
        path.slice('/categories/transactions/'.length)
      );
      const transactionsPerCategory = state.transactions.filter(
        (tx) =>
          String(tx.category_id) === String(categoryId) &&
          matchesMonthYear(tx.date, monthParam, yearParam)
      );
      return json(200, { transactionsPerCategory });
    }

    if (method === 'POST' && path === '/transactions') {
      const items = Array.isArray(payload.transactions)
        ? payload.transactions
        : [payload];
      const created = items.map((item) => {
        const entry = {
          id: state.nextId++,
          description: item.description || '',
          amount: Number(item.amount) || 0,
          category: item.category || 'Outros',
          category_id: String(item.category_id || 'outros'),
          date: item.date || '2026-12-15',
          is_a_fixed_transaction: false,
        };
        state.transactions.push(entry);
        return entry;
      });
      return json(201, { transactionsPerCategory: created });
    }

    if (method === 'PUT' && path.startsWith('/transactions/')) {
      const id = path.slice('/transactions/'.length);
      const data = Array.isArray(payload.transactions)
        ? payload.transactions[0]
        : payload;
      const idx = state.transactions.findIndex(
        (tx) => String(tx.id) === String(id)
      );
      if (idx === -1) {
        return json(404, { detail: 'Transaction not found' });
      }
      state.transactions[idx] = {
        ...state.transactions[idx],
        ...data,
        id: state.transactions[idx].id,
        amount:
          data.amount !== undefined
            ? Number(data.amount)
            : state.transactions[idx].amount,
      };
      return json(200, state.transactions[idx]);
    }

    if (method === 'DELETE' && path.startsWith('/transactions/')) {
      const id = path.slice('/transactions/'.length);
      state.transactions = state.transactions.filter(
        (tx) => String(tx.id) !== String(id)
      );
      return json(200, { ok: true });
    }

    if (method === 'GET' && path === '/fixed_transactions') {
      alignDefaultFixturesToMonthYear(monthParam, yearParam);
      return json(
        200,
        state.fixedTransactions.filter((item) =>
          isFixedActiveInMonth(item, monthParam, yearParam)
        )
      );
    }

    if (method === 'POST' && path === '/fixed_transactions') {
      const dateStr = payload.date || '2026-12-15';
      const effFrom = monthKeyToDate(
        toMonthKey(payload.effective_from || dateStr) || '2026-12'
      );
      const effUntil = payload.effective_until
        ? monthKeyToDate(toMonthKey(payload.effective_until))
        : null;
      const id = state.nextId++;
      const entry = {
        id,
        series_id: `series-${id}`,
        description: payload.description || '',
        amount: Number(payload.amount) || 0,
        category: payload.category || 'Custos Fixos',
        category_id: String(payload.category_id || 'outros'),
        date: dateStr,
        effective_from: effFrom,
        effective_until: effUntil,
        is_a_fixed_transaction: true,
      };
      state.fixedTransactions.push(entry);
      return json(201, entry);
    }

    if (method === 'PUT' && path.startsWith('/fixed_transactions/')) {
      const id = path.slice('/fixed_transactions/'.length);
      const idx = state.fixedTransactions.findIndex(
        (tx) => String(tx.id) === String(id)
      );
      if (idx === -1) {
        return json(404, { detail: 'Fixed transaction not found' });
      }

      const current = state.fixedTransactions[idx];
      const scope = payload.scope || url.searchParams.get('scope') || 'all';
      const reqMonth = payload.month || monthParam;
      const reqYear = payload.year || yearParam;
      const targetKey =
        reqMonth && reqYear
          ? `${String(Number(reqYear))}-${String(Number(reqMonth)).padStart(2, '0')}`
          : null;

      const contentUpdates = {};
      for (const field of ['description', 'amount', 'category', 'category_id', 'date']) {
        if (payload[field] !== undefined) {
          contentUpdates[field] =
            field === 'amount' ? Number(payload[field]) : payload[field];
        }
      }
      const hasExplicitEnd = Object.prototype.hasOwnProperty.call(
        payload,
        'effective_until'
      );
      const explicitEndDate = hasExplicitEnd
        ? monthKeyToDate(toMonthKey(payload.effective_until))
        : undefined;

      const seriesId = current.series_id || `series-${current.id}`;
      current.series_id = seriesId;

      if (scope === 'all') {
        for (const sl of state.fixedTransactions) {
          if (sl.series_id === seriesId) {
            Object.assign(sl, contentUpdates);
          }
        }
        if (hasExplicitEnd) {
          const endKey = toMonthKey(explicitEndDate);
          if (endKey) {
            state.fixedTransactions = state.fixedTransactions.filter((sl) => {
              if (sl.series_id !== seriesId) return true;
              const startKey = toMonthKey(sl.effective_from);
              if (startKey && startKey > endKey) return false;
              const slEndKey = toMonthKey(sl.effective_until);
              if (!slEndKey || slEndKey > endKey) {
                sl.effective_until = explicitEndDate;
              }
              return true;
            });
          } else {
            const slices = state.fixedTransactions.filter(
              (sl) => sl.series_id === seriesId
            );
            if (slices.length > 0) {
              slices[slices.length - 1].effective_until = null;
            }
          }
        }
        return json(200, current);
      }

      if (scope === 'from_this_month' && targetKey) {
        const futureSlices = state.fixedTransactions.filter(
          (sl) =>
            sl.series_id === seriesId &&
            sl.id !== current.id &&
            toMonthKey(sl.effective_from) > targetKey
        );
        let inheritedEnd = current.effective_until || null;
        if (hasExplicitEnd) {
          inheritedEnd = explicitEndDate;
        } else {
          const relevant = [current, ...futureSlices];
          if (relevant.some((sl) => !sl.effective_until)) {
            inheritedEnd = null;
          } else {
            inheritedEnd = relevant
              .map((sl) => sl.effective_until)
              .sort()
              .pop();
          }
        }
        const futureIds = new Set(futureSlices.map((sl) => sl.id));
        state.fixedTransactions = state.fixedTransactions.filter(
          (sl) => !futureIds.has(sl.id)
        );
        const startKey = toMonthKey(current.effective_from);
        if (startKey && startKey < targetKey) {
          current.effective_until = monthKeyToDate(shiftMonthKey(targetKey, -1));
          const newSlice = {
            ...current,
            ...contentUpdates,
            id: state.nextId++,
            series_id: seriesId,
            effective_from: monthKeyToDate(targetKey),
            effective_until: inheritedEnd,
          };
          state.fixedTransactions.push(newSlice);
          return json(200, newSlice);
        }
        Object.assign(current, contentUpdates, {
          effective_from: current.effective_from || monthKeyToDate(targetKey),
          effective_until: inheritedEnd,
        });
        return json(200, current);
      }

      if (scope === 'this_month' && targetKey) {
        const origStart = toMonthKey(current.effective_from);
        const origEnd = toMonthKey(current.effective_until);
        const origEndDate = current.effective_until || null;
        const startsAtTarget = origStart === targetKey;
        const endsAtTarget = origEnd === targetKey;

        if (startsAtTarget && endsAtTarget) {
          Object.assign(current, contentUpdates);
          return json(200, current);
        }
        if (startsAtTarget) {
          state.fixedTransactions.push({
            ...current,
            id: state.nextId++,
            series_id: seriesId,
            effective_from: monthKeyToDate(shiftMonthKey(targetKey, 1)),
            effective_until: origEndDate,
          });
          Object.assign(current, contentUpdates, {
            effective_until: monthKeyToDate(targetKey),
          });
          return json(200, current);
        }
        const targetSlice = {
          ...current,
          ...contentUpdates,
          id: state.nextId++,
          series_id: seriesId,
          effective_from: monthKeyToDate(targetKey),
          effective_until: monthKeyToDate(targetKey),
        };
        if (!endsAtTarget) {
          state.fixedTransactions.push({
            ...current,
            id: state.nextId++,
            series_id: seriesId,
            effective_from: monthKeyToDate(shiftMonthKey(targetKey, 1)),
            effective_until: origEndDate,
          });
        }
        current.effective_until = monthKeyToDate(shiftMonthKey(targetKey, -1));
        state.fixedTransactions.push(targetSlice);
        return json(200, targetSlice);
      }

      Object.assign(current, contentUpdates);
      return json(200, current);
    }

    if (method === 'DELETE' && path.startsWith('/fixed_transactions/')) {
      const id = path.slice('/fixed_transactions/'.length);
      const current = state.fixedTransactions.find(
        (tx) => String(tx.id) === String(id)
      );
      if (!current) {
        return json(404, { detail: 'Fixed transaction not found' });
      }
      const scope = url.searchParams.get('scope') || 'all';
      const targetKey =
        monthParam && yearParam
          ? `${String(Number(yearParam))}-${String(Number(monthParam)).padStart(2, '0')}`
          : null;
      const seriesId = current.series_id || `series-${current.id}`;

      if (scope === 'all' || !targetKey) {
        state.fixedTransactions = state.fixedTransactions.filter(
          (tx) => (tx.series_id || `series-${tx.id}`) !== seriesId
        );
        return json(200, { ok: true });
      }

      if (scope === 'from_this_month') {
        state.fixedTransactions = state.fixedTransactions.filter((tx) => {
          if (tx.id === current.id) return true;
          if ((tx.series_id || `series-${tx.id}`) !== seriesId) return true;
          return toMonthKey(tx.effective_from) <= targetKey;
        });
        const startKey = toMonthKey(current.effective_from);
        if (startKey && startKey < targetKey) {
          current.effective_until = monthKeyToDate(shiftMonthKey(targetKey, -1));
        } else {
          state.fixedTransactions = state.fixedTransactions.filter(
            (tx) => tx.id !== current.id
          );
        }
        return json(200, { ok: true });
      }

      // scope === 'this_month'
      const origStart = toMonthKey(current.effective_from);
      const origEnd = toMonthKey(current.effective_until);
      const origEndDate = current.effective_until || null;
      if (origStart === targetKey && origEnd === targetKey) {
        state.fixedTransactions = state.fixedTransactions.filter(
          (tx) => tx.id !== current.id
        );
      } else if (origStart === targetKey) {
        current.effective_from = monthKeyToDate(shiftMonthKey(targetKey, 1));
      } else if (origEnd === targetKey) {
        current.effective_until = monthKeyToDate(shiftMonthKey(targetKey, -1));
      } else {
        state.fixedTransactions.push({
          ...current,
          id: state.nextId++,
          series_id: seriesId,
          effective_from: monthKeyToDate(shiftMonthKey(targetKey, 1)),
          effective_until: origEndDate,
        });
        current.effective_until = monthKeyToDate(shiftMonthKey(targetKey, -1));
      }
      return json(200, { ok: true });
    }

    if (method === 'GET' && path === '/accounts') {
      return json(200, state.accounts);
    }

    if (method === 'POST' && path === '/accounts') {
      const accountPayload = payload.account || payload;
      const entry = {
        id: state.nextId++,
        bank_name: accountPayload.bank_name || 'Conta',
        balance: Number(accountPayload.balance) || 0,
        primary_color: accountPayload.primary_color || '820AD1',
      };
      state.accounts.push(entry);
      return json(201, entry);
    }

    return json(404, { detail: `Unhandled mock route: ${method} ${path}` });
  };

  await page.route(
    'https://finrott-backend-rails-0065747041b6.herokuapp.com/**',
    handleBackendRoute
  );
  await page.route('http://localhost:8000/**', handleBackendRoute);
  await page.route('http://127.0.0.1:8000/**', handleBackendRoute);

  return { state };
}
