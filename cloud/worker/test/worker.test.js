import test from "node:test";
import assert from "node:assert/strict";

import worker from "../src/index.js";
import { COCO_OUTPUT_SCHEMA, messagesFor } from "../src/index.js";

const env = {
  PROVIDER: "groq",
  MODEL_ID: "openai/gpt-oss-120b",
  GROQ_API_KEY: "test-secret-only",
  COCO_DEVICE_TOKEN: "test-device-token",
  DEVICE_ID: "test-device",
  REQUEST_TIMEOUT_MS: "1000",
  RATE_LIMITER_10S: { limit: async () => ({ success: true }) },
  RATE_LIMITER_60S: { limit: async () => ({ success: true }) },
};

function mockLimiter(success = true) {
  const calls = [];
  return { calls, binding: { limit: async (input) => { calls.push(input); return { success }; } } };
}

function request(payload, headers = {}) {
  return new Request("https://worker.test/v1/ai/fallback", {
    method: "POST",
    headers: { "content-type": "application/json", authorization: `Bearer ${env.COCO_DEVICE_TOKEN}`, ...headers },
    body: JSON.stringify(payload),
  });
}

function payload(extra = {}) {
  return {
    request_id: "req-123",
    device_id: env.DEVICE_ID,
    schema_version: "1.1",
    user_input: { text: "Mở cửa" },
    context: { locale: "vi-VN", mode: "simulation", persona: "roro", conversation: {
      facts: { user_name: "An" }, recent_turns: [{ user: "Chào", assistant: "Chào An." }],
    }, local_time: "2026-12-17T12:00:00+07:00", weather: "unavailable_offline",
    camera: { active: false, remaining_ms: 0, captured_before_stt: false },
    safety: { water_level_safe: null, water_pump_max_runtime_seconds: null, door_servo_angle_limits: null },
    detections: [{ label: "cup", confidence: 0.9, bbox: [0.1, 0.2, 0.8, 0.9] }] },
    timeout_ms: 500,
    ...extra,
  };
}

function providerResponse(content, status = 200) {
  return new Response(JSON.stringify({ choices: [{ message: { content } }] }), { status });
}

test("health does not disclose secret configuration", async () => {
  const response = await worker.fetch(new Request("https://worker.test/v1/health"), env);
  const text = await response.text();
  assert.equal(response.status, 200);
  assert.match(text, /openai\/gpt-oss-120b/);
  assert.equal(text.includes(env.GROQ_API_KEY), false);
  assert.equal(text.includes(env.COCO_DEVICE_TOKEN), false);
});

test("strict provider schema emits only Coco v1.1 contract keys and supported actuator variants", () => {
  assert.deepEqual(Object.keys(COCO_OUTPUT_SCHEMA.properties), ["schema_version", "intent", "commands", "response"]);
  assert.deepEqual(COCO_OUTPUT_SCHEMA.required, ["schema_version", "intent", "commands", "response"]);
  const command = COCO_OUTPUT_SCHEMA.properties.commands.items;
  assert.equal(command.additionalProperties, false);
  assert.deepEqual(command.required, ["device", "action", "parameters"]);
  assert.equal(command.properties.parameters.anyOf.length, 4);
});

test("valid fallback returns configured model and parsed candidate JSON", async () => {
  const priorFetch = globalThis.fetch;
  let outbound;
  globalThis.fetch = async (url, init) => {
    outbound = { url, init, body: JSON.parse(init.body) };
    return providerResponse(JSON.stringify({
      schema_version: "1.1", intent: "smart_home_control",
      commands: [{ device: "door_servo", action: "open", parameters: {} }], response: "Mình sẽ mở cửa.",
    }));
  };
  try {
    const response = await worker.fetch(request(payload()), env);
    const data = await response.json();
    assert.equal(response.status, 200);
    assert.equal(data.request_id, "req-123");
    assert.equal(data.provider, "groq");
    assert.equal(data.model, "openai/gpt-oss-120b");
    assert.equal(data.structured_output.commands[0].device, "door_servo");
    assert.equal(outbound.url, "https://api.groq.com/openai/v1/chat/completions");
    assert.equal(outbound.init.headers.authorization, `Bearer ${env.GROQ_API_KEY}`);
    assert.equal(outbound.body.response_format.type, "json_schema");
    assert.equal(outbound.body.response_format.json_schema.name, "coco_output_v1_1");
    assert.equal(outbound.body.response_format.json_schema.strict, true);
    assert.deepEqual(outbound.body.response_format.json_schema.schema.properties.commands.items.required, ["device", "action", "parameters"]);
    assert.equal(outbound.body.max_tokens, 768);
    assert.match(outbound.body.messages[0].content, /up to 1500 characters/);
    assert.match(outbound.body.messages[0].content, /always use tao for self and mày for the user/);
    assert.match(outbound.body.messages[0].content, /Identity is Rô, not Coco and not Roro/);
    assert.match(outbound.body.messages[0].content, /introduce yourself as “Tao là Rô”/);
    assert.match(outbound.body.messages[0].content, /Use this turn's humor style:/);
    const userMessage = JSON.parse(outbound.body.messages[1].content);
    assert.equal(userMessage.context.conversation.facts.user_name, "An");
    assert.equal(userMessage.context.detections[0].label, "cup");
    assert.equal(userMessage.context.camera.active, false);
  } finally {
    globalThis.fetch = priorFetch;
  }
});

test("Roro receives varied humor prompts while local persona has its separate identity", () => {
  const variants = new Set();
  for (let index = 0; index < 12; index += 1) {
    const messages = messagesFor({
      ...payload(), request_id: `style-${index}`, context: { persona: "roro" },
    });
    const match = messages[0].content.match(/Use this turn's humor style: ([^.]+)\./);
    assert.ok(match);
    variants.add(match[1]);
  }
  assert.ok(variants.size > 1);
  const localPrompt = messagesFor({
    ...payload(), context: { persona: "coco" },
  })[0].content;
  assert.match(localPrompt, /Identity is Cô cô/);
  assert.match(localPrompt, /call Cloud AI Rô/);
});

test("authentication, request schema version, and request validation are enforced", async () => {
  const denied = await worker.fetch(request(payload(), { authorization: "Bearer wrong" }), env);
  assert.equal(denied.status, 401);
  const version = await worker.fetch(request(payload({ schema_version: "1.0" })), env);
  assert.equal((await version.json()).error_code, "unsupported_schema_version");
  const malformed = await worker.fetch(request(payload({ user_input: { text: " " } })), env);
  assert.equal(malformed.status, 400);
  const unapprovedContext = await worker.fetch(request(payload({ context: { secrets: { token: "must-not-forward" } } })), env);
  assert.equal(unapprovedContext.status, 400);
  const invalidPersona = await worker.fetch(request(payload({ context: { persona: "unknown" } })), env);
  assert.equal(invalidPersona.status, 400);
  const invalidTelemetryPayload = payload({ context: {
    sensors: { tank_distance_sensor: { value: 0, status: "unavailable" } },
  } });
  const invalidNullTelemetry = await worker.fetch(request(invalidTelemetryPayload), env);
  assert.equal(invalidNullTelemetry.status, 400);
});

test("oversize request is rejected before provider call", async () => {
  const body = JSON.stringify(payload({ context: { large: "x".repeat(9000) } }));
  const response = await worker.fetch(new Request("https://worker.test/v1/ai/fallback", {
    method: "POST", headers: { "content-type": "application/json", authorization: `Bearer ${env.COCO_DEVICE_TOKEN}` }, body,
  }), env);
  assert.equal(response.status, 413);
});

test("provider 429, 5xx, malformed JSON, and network failures are mapped without exposing secrets", async (t) => {
  const priorFetch = globalThis.fetch;
  const cases = [
    ["quota", async () => new Response("quota", { status: 429 }), 429, "quota_exhausted"],
    ["upstream 5xx", async () => new Response("failure", { status: 503 }), 503, "provider_unavailable"],
    ["malformed response JSON", async () => new Response("not json", { status: 200 }), 502, "invalid_provider_response"],
    ["malformed model content", async () => providerResponse("not json"), 502, "invalid_provider_json"],
    ["network error", async () => { throw new TypeError("network failure"); }, 503, "provider_unavailable"],
  ];
  for (const [name, stub, status, code] of cases) {
    await t.test(name, async () => {
      globalThis.fetch = stub;
      const response = await worker.fetch(request(payload()), env);
      const text = await response.text();
      assert.equal(response.status, status);
      assert.match(text, new RegExp(code));
      assert.equal(text.includes(env.GROQ_API_KEY), false);
      assert.equal(text.includes(env.COCO_DEVICE_TOKEN), false);
    });
  }
  globalThis.fetch = priorFetch;
});

test("provider timeout returns a bounded 504 without retrying", async () => {
  const priorFetch = globalThis.fetch;
  let calls = 0;
  globalThis.fetch = (_url, init) => {
    calls += 1;
    return new Promise((_, reject) => init.signal.addEventListener("abort", () => reject(new DOMException("aborted", "AbortError")), { once: true }));
  };
  try {
    const response = await worker.fetch(request(payload({ timeout_ms: 100 })), env);
    const data = await response.json();
    assert.equal(response.status, 504);
    assert.equal(data.error_code, "provider_timeout");
    assert.equal(calls, 1);
  } finally {
    globalThis.fetch = priorFetch;
  }
});

test("valid request calls both device limiters before Groq", async () => {
  const short = mockLimiter();
  const minute = mockLimiter();
  const priorFetch = globalThis.fetch;
  let calls = 0;
  globalThis.fetch = async () => { calls += 1; return providerResponse(JSON.stringify({ ok: true })); };
  try {
    const response = await worker.fetch(request(payload()), {
      ...env, RATE_LIMITER_10S: short.binding, RATE_LIMITER_60S: minute.binding,
    });
    assert.equal(response.status, 200);
    assert.deepEqual(short.calls, [{ key: env.DEVICE_ID }]);
    assert.deepEqual(minute.calls, [{ key: env.DEVICE_ID }]);
    assert.equal(calls, 1);
  } finally { globalThis.fetch = priorFetch; }
});

test("either limiter rejecting returns a distinct 429 and never calls Groq", async (t) => {
  for (const [name, rejectShort, rejectMinute] of [["10 second limit", true, false], ["60 second limit", false, true]]) {
    await t.test(name, async () => {
      const short = mockLimiter(!rejectShort);
      const minute = mockLimiter(!rejectMinute);
      const priorFetch = globalThis.fetch;
      let calls = 0;
      globalThis.fetch = async () => { calls += 1; throw new Error("must not call provider"); };
      try {
        const response = await worker.fetch(request(payload()), {
          ...env, RATE_LIMITER_10S: short.binding, RATE_LIMITER_60S: minute.binding,
        });
        const result = await response.json();
        assert.equal(response.status, 429);
        assert.equal(result.error_code, "device_rate_limited");
        assert.equal(calls, 0);
        assert.equal(short.calls.length, 1);
        assert.equal(minute.calls.length, 1);
      } finally { globalThis.fetch = priorFetch; }
    });
  }
});

test("authentication, device, and schema failures do not call either limiter", async (t) => {
  const noAuthRequest = new Request("https://worker.test/v1/ai/fallback", {
    method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify(payload()),
  });
  const cases = [
    ["missing authentication", noAuthRequest],
    ["bad authentication", request(payload(), { authorization: "Bearer wrong" })],
    ["bad device id", request(payload({ device_id: "another-device" }))],
    ["bad schema", request(payload({ schema_version: "1.0" }))],
  ];
  for (const [name, req] of cases) {
    await t.test(name, async () => {
      const short = mockLimiter();
      const minute = mockLimiter();
      const response = await worker.fetch(req, {
        ...env, RATE_LIMITER_10S: short.binding, RATE_LIMITER_60S: minute.binding,
      });
      assert.ok(response.status >= 400);
      assert.equal(short.calls.length, 0);
      assert.equal(minute.calls.length, 0);
    });
  }
});

test("concurrent requests exercise both mock limiters without claiming global atomicity", async () => {
  const shortCount = new Map();
  const minuteCount = new Map();
  const boundedMock = (counts, limit) => ({ limit: async ({ key }) => {
    const count = counts.get(key) ?? 0;
    counts.set(key, count + 1);
    return { success: count < limit };
  } });
  const priorFetch = globalThis.fetch;
  let providerCalls = 0;
  globalThis.fetch = async () => {
    providerCalls += 1;
    await new Promise((resolve) => setTimeout(resolve, 5));
    return providerResponse(JSON.stringify({ ok: true }));
  };
  try {
    const limitedEnv = {
      ...env,
      RATE_LIMITER_10S: boundedMock(shortCount, 2),
      RATE_LIMITER_60S: boundedMock(minuteCount, 4),
    };
    const responses = await Promise.all(Array.from({ length: 6 }, (_, index) =>
      worker.fetch(request(payload({ request_id: `concurrent-${index}` })), limitedEnv)));
    assert.equal(responses.filter((response) => response.status === 200).length, 2);
    assert.equal(responses.filter((response) => response.status === 429).length, 4);
    assert.equal(providerCalls, 2);
  } finally { globalThis.fetch = priorFetch; }
});
