/**
 * =============================================================================
 * Grafana k6 Load Testing Script — Semantic Flood Inventory (SFi)
 * =============================================================================
 *
 * Target Production Architecture (Read-Only & Safe for Production):
 *   1. Web UI (Web GIS)   : https://sifi.wefgis.com
 *   2. Admin Panel UI     : https://sfiadminpanel.wefgis.com
 *   3. REST API           : https://sfirestapi.wefgis.com/api/v1
 *   4. GraphQL API        : https://sfigraphql.wefgis.com/api/v1/graphql
 *   5. Core NLP Pipeline  : https://sficorepipeline.wefgis.com
 *
 * Safety Guarantee:
 *   - 100% READ-ONLY operations (GET static shells, GET health/metadata,
 *     GET paginated articles, and read-only GraphQL SELECT queries to
 *     Ontotext GraphDB repository `flood-events-db`).
 *   - NEVER triggers heavy write/mutation endpoints (no crawler trigger/sync,
 *     no NLLB-200 translation, no BERT NER / OSM geocoding, no GraphDB publish).
 *
 * -----------------------------------------------------------------------------
 * CARA MENJALANKAN:
 * -----------------------------------------------------------------------------
 * 1. Smoke Test Cepat (1-2 VU selama 30 detik untuk cek konektivitas awal):
 *    k6 run -e PROFILE=smoke tests/load/sfi_k6_load_test.js
 *
 * 2. Full Load Test (Ramp-up bertahap hingga Peak 100 VUs -> Ramp-down):
 *    k6 run tests/load/sfi_k6_load_test.js
 *
 * 3. (Opsional) Menyertakan Autentikasi untuk Endpoint Read-Only Admin REST API
 *    (`/api/v1/articles` & `/api/v1/pipeline/health`):
 *    - Menggunakan JWT Token langsung:
 *      k6 run -e ADMIN_TOKEN="eyJhbGci..." tests/load/sfi_k6_load_test.js
 *    - Atau login otomatis 1x saat setup():
 *      k6 run -e ADMIN_EMAIL="admin@semanticflood.org" -e ADMIN_PASSWORD="YOUR_PASSWORD" tests/load/sfi_k6_load_test.js
 *
 * 4. (Opsional) Override URL (misalnya untuk uji coba di localhost atau ganti subdomain):
 *    k6 run \
 *      -e WEB_UI_URL="http://localhost:5174" \
 *      -e ADMIN_UI_URL="http://localhost:5173" \
 *      -e REST_API_BASE_URL="http://localhost:5000/api/v1" \
 *      -e GRAPHQL_URL="http://localhost:4000/api/v1/graphql" \
 *      -e CORE_PIPELINE_URL="http://localhost:8000" \
 *      tests/load/sfi_k6_load_test.js
 *
 * 5. Export hasil ringkasan ke JSON:
 *    k6 run --summary-export=reports/k6_summary_100vus.json tests/load/sfi_k6_load_test.js
 * =============================================================================
 */

import http from "k6/http";
import { check, group, sleep } from "k6";
import { Trend, Rate } from "k6/metrics";

// -----------------------------------------------------------------------------
// 1. Environment & Target URL Configuration
// -----------------------------------------------------------------------------
function stripTrailingSlash(url) {
  return String(url || "")
    .trim()
    .replace(/\/+$/, "");
}

const TARGETS = {
  WEB_UI: stripTrailingSlash(__ENV.WEB_UI_URL || "https://sifi.wefgis.com"),
  ADMIN_UI: stripTrailingSlash(
    __ENV.ADMIN_UI_URL || "https://sfiadminpanel.wefgis.com",
  ),
  REST_BASE: stripTrailingSlash(
    __ENV.REST_API_BASE_URL || "https://sfirestapi.wefgis.com/api/v1",
  ),
  GRAPHQL_ENDPOINT: stripTrailingSlash(
    __ENV.GRAPHQL_URL || "https://sfigraphql.wefgis.com/api/v1/graphql",
  ),
  CORE_PIPELINE: stripTrailingSlash(
    __ENV.CORE_PIPELINE_URL || "https://sficorepipeline.wefgis.com",
  ),
};

// Derive GraphQL REST health URL (/api/v1/health) from GraphQL endpoint
const GRAPHQL_HEALTH_URL = TARGETS.GRAPHQL_ENDPOINT.replace(
  /\/graphql$/,
  "/health",
);

// Core Pipeline health path (default `/api/v1/nlp/health`; override via -e CORE_HEALTH_PATH=/api/nlp/health if needed)
const CORE_HEALTH_PATH = __ENV.CORE_HEALTH_PATH || "/api/v1/nlp/health";

// Filter parameters for GraphQL Flood Events & Knowledge Graph queries
const SAMPLE_PROVINCES = [
  "Songkhla Province",
  "Bangkok Province",
  "Chiang Rai Province",
  "Chiang Mai Province",
  "Nakhon Si Thammarat Province",
];
const SAMPLE_KEYWORDS = ["Songkhla", "Hat Yai", "Chiang Rai", "Bangkok"];
const FILTER_START_DATE = __ENV.FILTER_START_DATE || "2024-01-01";
const FILTER_END_DATE = __ENV.FILTER_END_DATE || "2026-12-31";

// -----------------------------------------------------------------------------
// 2. Custom Per-Service Metrics (Clear Visibility in k6 CLI & Grafana)
// -----------------------------------------------------------------------------
const webUiDuration = new Trend("sfi_web_ui_duration_ms", true);
const adminUiDuration = new Trend("sfi_admin_ui_duration_ms", true);
const restApiDuration = new Trend("sfi_rest_api_duration_ms", true);
const graphqlApiDuration = new Trend("sfi_graphql_api_duration_ms", true);
const corePipelineDuration = new Trend("sfi_core_pipeline_duration_ms", true);
const graphqlLogicalErrors = new Rate("sfi_graphql_logical_errors");

// -----------------------------------------------------------------------------
// 3. Load Stages (Peak 100 VUs) & Thresholds
// -----------------------------------------------------------------------------
const PROFILE = (__ENV.PROFILE || "load").toLowerCase();

const LOAD_STAGES =
  PROFILE === "smoke"
    ? [
        { duration: "10s", target: 1 },
        { duration: "15s", target: 2 },
        { duration: "5s", target: 0 },
      ]
    : [
        { duration: "30s", target: 5 }, // Warm-up awal
        { duration: "45s", target: 25 }, // Ramp-up bertahap ke 25 VUs
        { duration: "45s", target: 50 }, // Beban menengah 50 VUs
        { duration: "1m", target: 100 }, // Beban puncak 100 VUs
        { duration: "30s", target: 25 }, // Penurunan bertahap ke 25 VUs
        { duration: "30s", target: 0 }, // Ramp-down selesai
      ];

export const options = {
  stages: LOAD_STAGES,
  thresholds: {
    // Global Reliability & Latency SLA
    http_req_failed: ["rate<0.05"], // Error HTTP global < 5% pada beban 100 VUs
    http_req_duration: ["p(95)<4000"], // Latency p(95) global < 4 detik
    checks: ["rate>0.95"], // Minimal 95% assertion checks lulus
    sfi_graphql_logical_errors: ["rate<0.05"],

    // Per-Service Latency Thresholds (via Tag & Custom Trend)
    "http_req_duration{service:web_ui}": ["p(95)<2500"],
    "http_req_duration{service:admin_ui}": ["p(95)<2500"],
    "http_req_duration{service:rest_api}": ["p(95)<3000"],
    "http_req_duration{service:graphql_api}": ["p(95)<5000"],
    "http_req_duration{service:core_pipeline}": ["p(95)<3500"],

    sfi_web_ui_duration_ms: ["p(95)<2500"],
    sfi_admin_ui_duration_ms: ["p(95)<2500"],
    sfi_rest_api_duration_ms: ["p(95)<3000"],
    sfi_graphql_api_duration_ms: ["p(95)<5000"],
    sfi_core_pipeline_duration_ms: ["p(95)<3500"],
  },
  userAgent: "SFi-k6-LoadTester/1.0 (ReadOnly-Safe-Audit-100VUs)",
};

// -----------------------------------------------------------------------------
// 4. GraphQL Read-Only Queries (Matched to SFi-frontend/src/services/api.js)
// -----------------------------------------------------------------------------
const GQL_STATS_AND_HEALTH = `
  query GetObservatoryOverview {
    getHealth {
      status
      repository
      tripleCount
    }
    getSpatialStatistics {
      totalProvinces
      totalEvents
      totalFloodLocations
      totalEvacuationLocations
      totalImpactRecords
    }
  }
`;

const GQL_PROVINCES_LIST = `
  query GetProvincesList {
    getProvinces {
      id
      nameEn
      nameTh
      lat
      lng
      eventCount
    }
  }
`;

const GQL_PROVINCE_DRILLDOWN = `
  query GetProvinceDrilldown($province: String!, $startDate: String, $endDate: String, $limit: Int) {
    getFloodEvents(
      province: $province
      startDate: $startDate
      endDate: $endDate
      limit: $limit
    ) {
      articleId
      titleEn
      publishDate
      floodLocations {
        id
        nameEn
        lat
        lng
      }
      evacuationLocations {
        id
        nameEn
        lat
        lng
      }
      impacts {
        id
        impactType
        quantityValue
        unit
      }
    }
    getEvacuationLocations(province: $province) {
      id
      nameEn
      lat
      lng
    }
  }
`;

const GQL_VISUAL_GRAPH = `
  query GetVisualGraph($province: String, $limit: Int) {
    getVisualGraph(province: $province, limit: $limit) {
      nodes {
        id
        label
        type
        adminLevel
      }
      edges {
        source
        target
        label
      }
    }
  }
`;

const GQL_SEMANTIC_SEARCH = `
  query SearchKG($keyword: String!, $limit: Int) {
    searchKnowledgeGraph(keyword: $keyword, limit: $limit) {
      id
      nameEn
      type
      provinceName
      lat
      lng
    }
  }
`;

// -----------------------------------------------------------------------------
// 5. Optional One-Time Setup (Fetches Admin JWT Once if Credentials Provided)
// -----------------------------------------------------------------------------
export function setup() {
  let token = (__ENV.ADMIN_TOKEN || "").trim();

  if (!token && __ENV.ADMIN_EMAIL && __ENV.ADMIN_PASSWORD) {
    const loginRes = http.post(
      `${TARGETS.REST_BASE}/auth/login`,
      JSON.stringify({
        email: __ENV.ADMIN_EMAIL,
        password: __ENV.ADMIN_PASSWORD,
      }),
      {
        headers: { "Content-Type": "application/json" },
        tags: { service: "rest_api", endpoint: "auth_login_setup" },
      },
    );

    if (loginRes.status === 200) {
      try {
        const body = loginRes.json();
        token = body.token || (body.data && body.data.token) || "";
      } catch (_) {
        token = "";
      }
    }
  }

  return { token };
}

// Helper for executing & validating read-only GraphQL queries
function postGraphQL(operationName, query, variables = {}) {
  const payload = JSON.stringify({
    operationName,
    query,
    variables,
  });

  const res = http.post(TARGETS.GRAPHQL_ENDPOINT, payload, {
    headers: { "Content-Type": "application/json" },
    tags: { service: "graphql_api", operation: operationName },
    timeout: "20s",
  });

  graphqlApiDuration.add(res.timings.duration);

  let hasErrors = false;
  let hasData = false;
  try {
    const parsed = res.json();
    hasErrors = Array.isArray(parsed.errors) && parsed.errors.length > 0;
    hasData = Boolean(parsed && parsed.data);
  } catch (_) {
    hasErrors = true;
  }

  graphqlLogicalErrors.add(hasErrors ? 1 : 0);

  check(res, {
    [`GraphQL [${operationName}] HTTP 200`]: (r) => r.status === 200,
    [`GraphQL [${operationName}] valid data & no errors`]: () =>
      hasData && !hasErrors,
  });

  return res;
}

// -----------------------------------------------------------------------------
// 6. Main Virtual User (VU) Execution Scenario
// -----------------------------------------------------------------------------
export default function (data) {
  const selectedProvince =
    SAMPLE_PROVINCES[Math.floor(Math.random() * SAMPLE_PROVINCES.length)];
  const selectedKeyword =
    SAMPLE_KEYWORDS[Math.floor(Math.random() * SAMPLE_KEYWORDS.length)];

  // ===========================================================================
  // GROUP 1: Web UI — Public Spatial Flood Observatory (https://sifi.wefgis.com)
  // ===========================================================================
  group("01_Web_UI", () => {
    const res = http.get(`${TARGETS.WEB_UI}/`, {
      tags: { service: "web_ui", endpoint: "landing_page" },
      timeout: "15s",
    });
    webUiDuration.add(res.timings.duration);

    check(res, {
      "Web UI HTTP 200": (r) => r.status === 200,
      "Web UI serves HTML document": (r) =>
        Boolean(
          r.body &&
          (r.body.includes('<div id="root"') ||
            r.body.includes("<!doctype html") ||
            r.body.includes("<!DOCTYPE html")),
        ),
    });
  });

  sleep(0.5);

  // ===========================================================================
  // GROUP 2: Admin Panel UI (https://sfiadminpanel.wefgis.com)
  // ===========================================================================
  group("02_Admin_Panel_UI", () => {
    const res = http.get(`${TARGETS.ADMIN_UI}/`, {
      tags: { service: "admin_ui", endpoint: "admin_spa_shell" },
      timeout: "15s",
    });
    adminUiDuration.add(res.timings.duration);

    check(res, {
      "Admin Panel UI HTTP 200": (r) => r.status === 200,
      "Admin Panel UI serves HTML document": (r) =>
        Boolean(
          r.body &&
          (r.body.includes('<div id="root"') ||
            r.body.includes("<!doctype html") ||
            r.body.includes("<!DOCTYPE html")),
        ),
    });
  });

  sleep(0.5);

  // ===========================================================================
  // GROUP 3: REST API — SFi-admin-service (https://sfirestapi.wefgis.com/api/v1)
  // ===========================================================================
  group("03_REST_API", () => {
    // 3a. Public Health Check (No Auth Required)
    const healthRes = http.get(`${TARGETS.REST_BASE}/health`, {
      tags: { service: "rest_api", endpoint: "health" },
      timeout: "15s",
    });
    restApiDuration.add(healthRes.timings.duration);

    check(healthRes, {
      "REST /health HTTP 200": (r) => r.status === 200,
      "REST /health status OK": (r) => {
        try {
          return r.json().status === "OK";
        } catch (_) {
          return false;
        }
      },
    });

    // 3b. Authenticated Read-Only Endpoints (Executed only if ADMIN_TOKEN or credentials provided)
    if (data && data.token) {
      const authHeaders = {
        Authorization: `Bearer ${data.token}`,
        "Content-Type": "application/json",
      };

      const articlesRes = http.get(
        `${TARGETS.REST_BASE}/articles?page=1&limit=10&status=PUBLISHED_TO_KG`,
        {
          headers: authHeaders,
          tags: { service: "rest_api", endpoint: "articles_list_readonly" },
          timeout: "15s",
        },
      );
      restApiDuration.add(articlesRes.timings.duration);

      check(articlesRes, {
        "REST GET /articles HTTP 200": (r) => r.status === 200,
        "REST GET /articles returns array": (r) => {
          try {
            return Array.isArray(r.json().data);
          } catch (_) {
            return false;
          }
        },
      });

      const pipeHealthRes = http.get(`${TARGETS.REST_BASE}/pipeline/health`, {
        headers: authHeaders,
        tags: { service: "rest_api", endpoint: "pipeline_health_readonly" },
        timeout: "15s",
      });
      restApiDuration.add(pipeHealthRes.timings.duration);

      check(pipeHealthRes, {
        "REST GET /pipeline/health HTTP 200": (r) => r.status === 200,
        "REST /pipeline/health GraphDB CONNECTED": (r) => {
          try {
            const body = r.json();
            return (
              body.success === true && body.data.graphdb_status === "CONNECTED"
            );
          } catch (_) {
            return false;
          }
        },
      });
    }
  });

  sleep(0.5);

  // ===========================================================================
  // GROUP 4: GraphQL API -> GraphDB `flood-events-db`
  //          (https://sfigraphql.wefgis.com/api/v1/graphql)
  // ===========================================================================
  group("04_GraphQL_API", () => {
    // 4a. GraphQL Service Health Check
    const gqlHealthRes = http.get(GRAPHQL_HEALTH_URL, {
      tags: { service: "graphql_api", operation: "REST_Health" },
      timeout: "15s",
    });
    graphqlApiDuration.add(gqlHealthRes.timings.duration);
    check(gqlHealthRes, {
      "GraphQL /health HTTP 200": (r) => r.status === 200,
    });

    // 4b. Spatial Overview & GraphDB Repository Health (`flood-events-db`)
    postGraphQL("GetObservatoryOverview", GQL_STATS_AND_HEALTH);

    // 4c. All Provinces Aggregation Query
    postGraphQL("GetProvincesList", GQL_PROVINCES_LIST);

    // 4d. Province + Date Range Filter Drilldown (Flood Events & Evacuation Centers)
    postGraphQL("GetProvinceDrilldown", GQL_PROVINCE_DRILLDOWN, {
      province: selectedProvince,
      startDate: FILTER_START_DATE,
      endDate: FILTER_END_DATE,
      limit: 15,
    });

    // 4e. Knowledge Graph Network Visualization & Semantic Search (sampled 50% of iterations)
    if (Math.random() < 0.5) {
      postGraphQL("GetVisualGraph", GQL_VISUAL_GRAPH, {
        province: selectedProvince,
        limit: 25,
      });
    } else {
      postGraphQL("SearchKG", GQL_SEMANTIC_SEARCH, {
        keyword: selectedKeyword,
        limit: 10,
      });
    }
  });

  sleep(0.5);

  // ===========================================================================
  // GROUP 5: Core Pipeline — FastAPI NLP & Geoparsing Microservice (Read-Only)
  //          (https://sficorepipeline.wefgis.com)
  // ===========================================================================
  group("05_Core_Pipeline", () => {
    // 5a. Read-Only NLP & Model Health Status (/api/v1/nlp/health)
    const nlpHealthRes = http.get(
      `${TARGETS.CORE_PIPELINE}${CORE_HEALTH_PATH}`,
      {
        tags: { service: "core_pipeline", endpoint: "nlp_health" },
        timeout: "15s",
      },
    );
    corePipelineDuration.add(nlpHealthRes.timings.duration);

    check(nlpHealthRes, {
      "Core Pipeline /nlp/health HTTP 200": (r) => r.status === 200,
      "Core Pipeline status OK": (r) => {
        try {
          return r.json().status === "OK";
        } catch (_) {
          return false;
        }
      },
    });

    // 5b. Lightweight FastAPI OpenAPI Metadata Schema (Read-Only)
    const openApiRes = http.get(`${TARGETS.CORE_PIPELINE}/openapi.json`, {
      tags: { service: "core_pipeline", endpoint: "openapi_metadata" },
      timeout: "15s",
    });
    corePipelineDuration.add(openApiRes.timings.duration);

    check(openApiRes, {
      "Core Pipeline /openapi.json HTTP 200": (r) => r.status === 200,
    });
  });

  // Pacing jeda antar iterasi VU (1.5 - 2.5 detik) agar lebih bersahabat saat 100 VUs aktif
  sleep(1.5 + Math.random());
}
