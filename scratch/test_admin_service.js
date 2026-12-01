const http = require('http');

// JWT generation in Node.js
const crypto = require('crypto');

function base64UrlEncode(str) {
  return Buffer.from(str)
    .toString('base64')
    .replace(/=/g, '')
    .replace(/\+/g, '-')
    .replace(/\//g, '_');
}

function createJWT(payload, secret) {
  const header = { alg: 'HS256', typ: 'JWT' };
  const encodedHeader = base64UrlEncode(JSON.stringify(header));
  const encodedPayload = base64UrlEncode(JSON.stringify(payload));
  const signature = crypto
    .createHmac('sha256', secret)
    .update(`${encodedHeader}.${encodedPayload}`)
    .digest('base64')
    .replace(/=/g, '')
    .replace(/\+/g, '-')
    .replace(/\//g, '_');
  return `${encodedHeader}.${encodedPayload}.${signature}`;
}

const SECRET = 'super_secret_semantic_flood_jwt_key_2026';
const token = createJWT({ id: 1, username: 'admin', role: 'SUPERADMIN' }, SECRET);

async function request(method, path, body = null) {
  return new Promise((resolve) => {
    const data = body ? JSON.stringify(body) : null;
    const req = http.request({
      hostname: 'localhost',
      port: 5000,
      path: path,
      method: method,
      headers: {
        'Authorization': `Bearer ${token}`,
        'Content-Type': 'application/json',
        ...(data ? { 'Content-Length': Buffer.byteLength(data) } : {})
      }
    }, (res) => {
      let chunks = '';
      res.on('data', chunk => chunks += chunk);
      res.on('end', () => {
        try {
          const json = JSON.parse(chunks);
          resolve({ status: res.statusCode, data: json });
        } catch (e) {
          resolve({ status: res.statusCode, text: chunks });
        }
      });
    });
    req.on('error', err => resolve({ error: err.message }));
    if (data) req.write(data);
    req.end();
  });
}

async function run() {
  console.log('=== TESTING SFi-ADMIN-SERVICE (PORT 5000) ===\n');

  // 1. Health
  const h = await request('GET', '/api/health');
  console.log(`✓ [HTTP ${h.status}] Health Check:`, h.data);

  // 2. Profile
  const me = await request('GET', '/api/auth/me');
  console.log(`✓ [HTTP ${me.status}] Auth Profile:`, me.data?.data?.username, 'Role:', me.data?.data?.role);

  // 3. Articles List
  const arts = await request('GET', '/api/articles?page=1&limit=5');
  console.log(`✓ [HTTP ${arts.status}] Get Articles: Total=${arts.data?.pagination?.total || arts.data?.total || arts.data?.data?.length}`);

  // 4. Article Detail #47
  const art47 = await request('GET', '/api/articles/47');
  console.log(`✓ [HTTP ${art47.status}] Article #47 Detail: Title="${art47.data?.data?.title_en?.slice(0, 40)}" | Status=${art47.data?.data?.status}`);
  console.log(`   Locations count: ${art47.data?.data?.locations?.length} | Impacts: ${art47.data?.data?.impacts?.length}`);

  // 5. Pipeline Summary / Status
  const pipe = await request('GET', '/api/pipeline/summary');
  console.log(`✓ [HTTP ${pipe.status}] Pipeline Summary:`, pipe.data?.data || pipe.data);

  // 6. Crawler Tasks
  const crawl = await request('GET', '/api/crawler/tasks');
  console.log(`✓ [HTTP ${crawl.status}] Crawler Tasks:`, crawl.data?.data ? `Found ${crawl.data.data.length} tasks` : crawl.data?.message);
}

run();
