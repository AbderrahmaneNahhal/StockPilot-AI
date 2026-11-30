import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, expect, it, vi } from "vitest";
import { LabelPreview } from "./LabelPreview";

const mocks = vi.hoisted(() => ({ request: vi.fn() }));
vi.mock("../../services/client", () => ({ request: mocks.request }));
beforeEach(() => {
  mocks.request.mockReset();
  mocks.request.mockImplementation(
    async () => new Response("<html><body>Étiquette fictive</body></html>"),
  );
});

it("propose A4 et les formats thermiques, avec les réglages de navigateur", async () => {
  render(<LabelPreview ids={["code-fictif"]} onClose={vi.fn()} />);
  expect(screen.getByText(/En-têtes et pieds de page/)).toBeInTheDocument();
  const print = screen.getByRole("button", { name: "Imprimer" });
  expect(print).toBeDisabled();
  const iframe = await screen.findByTitle("Prévisualisation des étiquettes");
  expect(JSON.parse(mocks.request.mock.calls[0][1].body).layout).toBe("A4");
  fireEvent.load(iframe);
  expect(print).toBeEnabled();
  fireEvent.change(screen.getByLabelText("Support d’impression"), {
    target: { value: "THERMAL_80X45" },
  });
  expect(print).toBeDisabled();
  await waitFor(() => expect(mocks.request).toHaveBeenCalledTimes(2));
  expect(JSON.parse(mocks.request.mock.calls[1][1].body)).toEqual({
    barcode_ids: ["code-fictif"],
    copies: 1,
    layout: "THERMAL_80X45",
  });
  fireEvent.load(await screen.findByTitle("Prévisualisation des étiquettes"));
  expect(print).toBeEnabled();
  fireEvent.change(screen.getByLabelText("Support d’impression"), {
    target: { value: "THERMAL_100X50" },
  });
  await waitFor(() => expect(mocks.request).toHaveBeenCalledTimes(3));
  expect(JSON.parse(mocks.request.mock.calls[2][1].body).layout).toBe(
    "THERMAL_100X50",
  );
});

it("refuse d’imprimer une ancienne mise en page si le nouveau support est trop étroit", async () => {
  render(<LabelPreview ids={["code-fictif"]} onClose={vi.fn()} />);
  fireEvent.load(await screen.findByTitle("Prévisualisation des étiquettes"));
  mocks.request.mockRejectedValueOnce(
    new Error("Code trop large pour une étiquette de 80 mm."),
  );
  fireEvent.change(screen.getByLabelText("Support d’impression"), {
    target: { value: "THERMAL_80X45" },
  });
  expect(await screen.findByRole("alert")).toHaveTextContent("Code trop large");
  expect(screen.getByRole("button", { name: "Imprimer" })).toBeDisabled();
  expect(
    screen.queryByTitle("Prévisualisation des étiquettes"),
  ).not.toBeInTheDocument();
});
