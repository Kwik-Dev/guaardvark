// The Prompt card in FFmpeg mode: the mode is offered, the still picker stays,
// and the camera panel replaces the prompt box and its tools.
import React from "react";
import { fireEvent, render, screen } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import VideoPromptCard from "./VideoPromptCard";

const CONFIG = {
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

// Everything the card reads in FFmpeg mode; the AI-only props are inert here.
const baseProps = (over = {}) => ({
  applyPromptPreset: vi.fn(),
  controlsDisabled: false,
  dragActive: false,
  endFrame: null,
  endFrameModes: [],
  fetchPromptPreview: vi.fn(),
  ffConfig: CONFIG,
  ffError: "",
  ffGenerating: false,
  ffResults: null,
  fidelityMode: false,
  fileInputRef: { current: null },
  handleDragLeave: vi.fn(),
  handleDragOver: vi.fn(),
  handleDrop: vi.fn(),
  handleEndFrameUpload: vi.fn(),
  handleFfmpegGenerate: vi.fn(),
  handleFileUpload: vi.fn(),
  inputMode: "ffmpeg",
  insertPromptTag: vi.fn(),
  isUploading: false,
  isUploadingEndFrame: false,
  lookAndFeel: "",
  model: "wan22-5b",
  modelCaps: { modes: ["t2v"] },
  modelMeta: {},
  negativePrompt: "",
  openGallery: vi.fn(),
  parsedPrompts: [],
  previewCounts: { shown: 0, total: 0 },
  previewEnhanced: "",
  previewLoading: false,
  previewVerbatim: false,
  promptGallery: null,
  promptInputRef: { current: null },
  promptPresets: [],
  promptStyle: "cinematic",
  promptsText: "",
  refBoard: { images: [], videos: [], audios: [] },
  refFit: {},
  refLimits: {},
  refModelIds: [],
  refProblems: [],
  removeSelectedImage: vi.fn(),
  selectedImages: [{ id: "1_a.png", path: "/tmp/a.png", thumbnailUrl: "/t/a.png", name: "a.png" }],
  selectedPromptPreset: "",
  setEndFrame: vi.fn(),
  setError: vi.fn(),
  setFfConfig: vi.fn(),
  setFfResults: vi.fn(),
  setFidelityMode: vi.fn(),
  setInputMode: vi.fn(),
  setLookAndFeel: vi.fn(),
  setNegativePrompt: vi.fn(),
  setPreviewEnhanced: vi.fn(),
  setPromptsText: vi.fn(),
  setRefBoard: vi.fn(),
  setShowPreview: vi.fn(),
  showPreview: false,
  storyboardMode: false,
  storyboardShots: 6,
  verbatimPrompts: false,
  ...over,
});

describe("VideoPromptCard in FFmpeg mode", () => {
  it("offers FFmpeg beside the AI input modes", () => {
    render(<VideoPromptCard {...baseProps()} />);
    expect(screen.getByRole("button", { name: "FFmpeg" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Text" })).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Image" })).toBeInTheDocument();
  });

  it("shows the camera panel instead of the prompt box", () => {
    render(<VideoPromptCard {...baseProps()} />);
    expect(screen.getByRole("button", { name: /Generate FFmpeg clips/i })).toBeInTheDocument();
    // The AI prompt box and its tools are gone in this mode.
    expect(screen.queryByLabelText(/What do you want to see\?/)).not.toBeInTheDocument();
    expect(screen.queryByLabelText("Look & Feel")).not.toBeInTheDocument();
  });

  it("keeps the still picker, because that is what FFmpeg turns into clips", () => {
    render(<VideoPromptCard {...baseProps()} />);
    expect(screen.getByText(/drop images/i)).toBeInTheDocument();
    expect(screen.getByAltText("a.png")).toBeInTheDocument();
  });

  it("hands Generate to the page's FFmpeg action", () => {
    const handleFfmpegGenerate = vi.fn();
    render(<VideoPromptCard {...baseProps({ handleFfmpegGenerate })} />);
    fireEvent.click(screen.getByRole("button", { name: /Generate FFmpeg clips/i }));
    expect(handleFfmpegGenerate).toHaveBeenCalledTimes(1);
  });

  it("keeps the prompt box for the AI modes", () => {
    render(<VideoPromptCard {...baseProps({ inputMode: "text" })} />);
    expect(screen.queryByRole("button", { name: /Generate FFmpeg clips/i })).not.toBeInTheDocument();
    expect(screen.getByLabelText(/What do you want to see\?/)).toBeInTheDocument();
  });
});
