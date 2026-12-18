export default {
  server: {
    proxy: {
      "/api": {
        target: "http://127.0.0.1:8013",
        rewrite: (path) => path.slice(4),
      },
    },
  },
};
