export default function NotFound() {
  return (
    <div className="py-16">
      <h1 className="text-4xl font-black tracking-tight">There is no page here</h1>
      <p className="mt-4">
        <a href="/" className="underline underline-offset-4">
          Go to the start
        </a>{" "}
        to choose a PDF.
      </p>
    </div>
  );
}
