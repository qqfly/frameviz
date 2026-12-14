import { describe, expect, it } from "vitest";
import { validateCommandArgs } from "../commandValidation";

describe("command argument validation", () => {
  it("accepts a valid create_buffer args", () => {
    const result = validateCommandArgs("create_buffer", {
      size_bytes: 12,
      dtype: "f32",
      shape: [1, 3],
    });
    expect(result.ok).toBe(true);
  });

  it("rejects invalid dtype in create_buffer", () => {
    const result = validateCommandArgs("create_buffer", {
      size_bytes: 12,
      dtype: "f64",
    });
    expect(result.ok).toBe(false);
  });

  it("allows an empty instance frame but rejects negative buffer dimensions", () => {
    expect(validateCommandArgs("create_buffer", {
      size_bytes: 0,
      dtype: "f32",
      shape: [0, 3],
    }).ok).toBe(true);
    expect(validateCommandArgs("update_instances", {
      handle: "h_1",
      positions: { buffer_id: "b_1", dtype: "f32", shape: [0, 3] },
    }).ok).toBe(true);
    expect(validateCommandArgs("create_buffer", {
      size_bytes: 0,
      dtype: "f32",
      shape: [-1, 3],
    }).ok).toBe(false);
    expect(validateCommandArgs("add_points", {
      scene_id: "s_1",
      chunks: [{ positions: { buffer_id: "b_1", dtype: "f32", shape: [0, 3] } }],
    }).ok).toBe(false);
  });

  it("rejects remove_object with both scene_id and view_id", () => {
    const result = validateCommandArgs("remove_object", {
      handle: "h_1",
      scene_id: "s_1",
      view_id: "v_1",
    });
    expect(result.ok).toBe(false);
  });

  it("requires fit_handle for reset_camera fit_object", () => {
    const result = validateCommandArgs("reset_camera", {
      view_id: "v_1",
      mode: "fit_object",
    });
    expect(result.ok).toBe(false);
  });

  it("accepts a separate camera projection or a complete look-at pose", () => {
    const validate = (camera_view: object) =>
      validateCommandArgs("set_camera_view", { view_id: "v_1", camera_view }).ok;
    expect(validate({ projection: { type: "perspective", fov: 50 } })).toBe(true);
    expect(validate({ eye: [1, 1, 1], target: [0, 0, 0], up: [0, 0, 1] })).toBe(true);
    expect(validate({ eye: [1, 1, 1] })).toBe(false);
    expect(validate({ projection: { type: "perspective", fov: 200 } })).toBe(false);
    expect(validate({})).toBe(false);
  });

  it("rejects invalid add_points positions shape", () => {
    const result = validateCommandArgs("add_points", {
      scene_id: "s_1",
      positions: { buffer_id: "b_1", dtype: "f32", shape: [3] },
    });
    expect(result.ok).toBe(false);
  });

  it("rejects invalid render mode", () => {
    const result = validateCommandArgs("set_render_mode", {
      view_id: "v_1",
      mode: "invalid",
    });
    expect(result.ok).toBe(false);
  });

  it("accepts add_mesh with smooth_shading", () => {
    const result = validateCommandArgs("add_mesh", {
      scene_id: "s_1",
      vertices: { buffer_id: "b_v", dtype: "f32", shape: [3, 3] },
      faces: { buffer_id: "b_f", dtype: "u32", shape: [1, 3] },
      smooth_shading: true,
    });
    expect(result.ok).toBe(true);
  });

  it("rejects add_mesh with invalid smooth_shading type", () => {
    const result = validateCommandArgs("add_mesh", {
      scene_id: "s_1",
      vertices: { buffer_id: "b_v", dtype: "f32", shape: [3, 3] },
      faces: { buffer_id: "b_f", dtype: "u32", shape: [1, 3] },
      smooth_shading: "true",
    });
    expect(result.ok).toBe(false);
  });
});

it("validates whole point replacements", () => {
  const positions = { buffer_id: "buf", dtype: "f32", shape: [1, 3] };
  const target = { scene_id: "s", handle: "cloud" };
  expect(validateCommandArgs("update_points", { ...target, positions }).ok).toBe(true);
  expect(validateCommandArgs("update_points", { ...target, chunks: [{ positions }] }).ok).toBe(true);
  expect(validateCommandArgs("update_points", { ...target, positions, parent: "other" }).ok).toBe(false);
  expect(validateCommandArgs("update_points", { ...target, positions: { ...positions, shape: [2, 2] } }).ok).toBe(false);
});
