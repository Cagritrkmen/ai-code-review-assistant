function makeHandlers(buttons) {
  var handlers = [];
  for (var i = 0; i < buttons.length; i++) {
    handlers.push(function () {
      return buttons[i].id;
    });
  }
  return handlers;
}
