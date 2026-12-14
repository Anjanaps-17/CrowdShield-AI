
from app import create_app
from flask_cors import CORS
from flask_socketio import SocketIO, emit

# Initialize Flask application
app = create_app()

# Enable CORS for frontend API requests
CORS(app)

# Initialize Socket.IO
socketio = SocketIO(
    app,
    cors_allowed_origins="*",
    async_mode="threading"
)


# Handle frontend connection
@socketio.on("connect")
def handle_connect():
    print("Frontend connected through WebSocket")


# Handle frontend disconnection
@socketio.on("disconnect")
def handle_disconnect():
    print("Frontend disconnected from WebSocket")


# Test event: send sample crowd data to the frontend
@socketio.on("request_test_update")
def send_test_update():
    crowd_data = {
        "crowd_count": 120,
        "density": "Medium",
        "risk_level": "Medium",
        "message": "Live update received from Flask!"
    }

    emit("crowd_update", crowd_data)


# Start the application
if __name__ == "__main__":
    socketio.run(
        app,
        host="0.0.0.0",
        port=5000,
        debug=True,
        allow_unsafe_werkzeug=True
    )
