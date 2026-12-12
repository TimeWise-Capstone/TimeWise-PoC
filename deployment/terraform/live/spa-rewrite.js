function handler(event) {
  var request = event.request;
  var uri = request.uri;
  var last = uri.split('/').pop();

  // Real files (assets/index-abc.js, favicon.ico) have a dot. Everything else
  // is a React route, so hand it index.html and let the router take over.
  if (uri.endsWith('/') || last.indexOf('.') === -1) {
    request.uri = '/index.html';
  }
  return request;
}
