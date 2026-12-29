import type { NextConfig } from "next";

const config: NextConfig = {
  output: "export",
  // /images becomes images/index.html, which every plain file server understands.
  trailingSlash: true,
  poweredByHeader: false,
};

export default config;
