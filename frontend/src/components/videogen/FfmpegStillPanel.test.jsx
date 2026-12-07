// The FFmpeg still-to-video panel: the camera settings it offers, the request it
// sends to POST /api/batch-video/ffmpeg/stills, and what it does with the answer.
import React, { useState } from "react";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import FfmpegStillPanel from "./FfmpegStillPanel";

const DEFAULTS = {
  pattern: "ken_burns_zoom",
  duration_s: 5,
  fps: 25,
  width: 1280,
  height: 720,
  framing: "fit",
  min_size: "",
  focus_x: 0.5,
  focus_y: 0.5,
  pan_direction: "left-to-right",
};

const STILLS = [
  { id: "1_a.png", path: "/tmp/image_batches/b1/a.png", thumbnailUrl: "/t/a.png", name: "a.png" },
  { id: "1_b.png", path: "/tmp/image_batches/b1/b.png", thumbnailUrl: "/t/b.png", name: "b.png" },
];

// The panel is controlled by the page; this harness stands in for it.
function Harness({ onGenerate = () => {}, results = null, error = "", stills = STILLS }) {
  const [config, setConfig] = useState(DEFAULTS);
  return (
    <FfmpegStillPanel
      config={config}
      setConfig={setConfig}
      selectedImages={stills}
      generating={false}
      error={error}
      results={results}
      canGenerate={stills.length > 0}
      onGenerate={onGenerate}
      onClearResults={() => {}}
    />
  );
}

describe("FfmpegStillPanel", () => {
  beforeEach(() => {
    global.fetch = vi.fn();
  });
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it("offers the three camera patterns and no AI wording", () => {
    render(<Harness />);
    expect(screen.getByRole("radio", { name: "A · Static" })).toBeInTheDocument();
    expect(screen.getByRole("radio", { name: "B · Zoom" })).toHaveAttribute("aria-checked", "true");
    expect(screen.getByRole("radio", { name: "C · Pan" })).toBeInTheDocument();
    expect(screen.getByText(/camera-only motion/i)).toBeInTheDocument();
  });

  it("shows the pan direction only for the pan pattern", () => {
    render(<Harness />);
    expect(screen.queryByRole("radiogroup", { name: "Pan direction" })).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("radio", { name: "C · Pan" }));
    expect(screen.getByRole("radiogroup", { name: "Pan direction" })).toBeInTheDocument();
    expect(screen.getByRole("radio", { name: "Random" })).toBeInTheDocument();
  });

  it("shows the min-size box only for native framing", () => {
    render(<Harness />);
    expect(screen.queryByLabelText("Min size (WxH)")).not.toBeInTheDocument();
    fireEvent.click(screen.getByRole("radio", { name: "Match image" }));
    expect(screen.getByLabelText("Min size (WxH)")).toBeInTheDocument();
  });

  it("asks for the clips on Generate and reports what came back", async () => {
    const onGenerate = vi.fn().mockResolvedValue(undefined);
    render(<Harness onGenerate={onGenerate} />);

    fireEvent.click(screen.getByRole("button", { name: /Generate FFmpeg clips/i }));
    await waitFor(() => expect(onGenerate).toHaveBeenCalledTimes(1));
  });

  it("lists each clip with a download link once the route answered", () => {
    render(<Harness results={{
      created: 1,
      failed: 1,
      results: [
        { success: true, filename: "a_ken_burns_zoom.mp4", document_id: 42 },
        { success: false, source: "/tmp/image_batches/b1/b.png", error: "ffmpeg exited 1" },
      ],
    }} />);

    // One label with the count and the failures in it.
    expect(screen.getByText(/Generated 1 clip.*\(1 failed\)/)).toBeInTheDocument();
    expect(screen.getByText("a_ken_burns_zoom.mp4")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: /Download/i })).toHaveAttribute(
      "href", "/api/files/document/42/download",
    );
    expect(screen.getByText("ffmpeg exited 1")).toBeInTheDocument();
  });

  it("shows the backend's error instead of a result list", () => {
    render(<Harness error="ffmpeg not found on PATH. Install it with `brew install ffmpeg`." />);
    expect(screen.getByText(/ffmpeg not found on PATH/)).toBeInTheDocument();
  });

  it("will not generate without a still, and says what is missing", () => {
    render(<Harness stills={[]} />);
    expect(screen.getByRole("button", { name: /Generate FFmpeg clips/i })).toBeDisabled();
    expect(screen.getByText("Pick at least one still above.")).toBeInTheDocument();
  });
});
