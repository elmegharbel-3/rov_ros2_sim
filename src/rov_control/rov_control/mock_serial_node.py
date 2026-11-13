import math
import rclpy
from rclpy.node import Node
from sensor_msgs.msg import Imu
from std_msgs.msg import Float32, Float32MultiArray


class MockSerial(Node):
    def __init__(self):
        super().__init__("mock_serial_node")
        self.current_depth = Float32()
        self.current_imu = Imu()
        self.motors_cmd = Float32MultiArray()

        # 1. Create Subscriber & Publishers FIRST
        self.motors_cmd_sub = self.create_subscription(
            Float32MultiArray,
            'rov/motors_cmd',
            self.motors_cmd_callback,
            10
        )

        self.current_imu_pub = self.create_publisher(
            Imu,
            'rov/imu',
            10
        )

        self.current_depth_pub = self.create_publisher(
            Float32,
            'rov/Depth',
            10
        )

        # 2. Create Timers AFTER publishers exist
        self.imu_timer = self.create_timer(0.01, self.publish_mock_imu)      # 100 Hz
        self.depth_timer = self.create_timer(0.02, self.publish_mock_depth)  # 50 Hz

    def motors_cmd_callback(self, msg: Float32MultiArray):
        self.motors_cmd = msg
        # microcontroller serial communication code here -->

    def publish_mock_imu(self):
        current_time = self.get_clock().now()

        # Metadata lives inside .header
        self.current_imu.header.stamp = current_time.to_msg()
        self.current_imu.header.frame_id = 'base_link'

        # Orientation Quaternion (level attitude)
        self.current_imu.orientation.x = 0.0
        self.current_imu.orientation.y = 0.0
        self.current_imu.orientation.z = 0.0
        self.current_imu.orientation.w = 1.0

        # Angular Velocity (rad/s)
        self.current_imu.angular_velocity.x = 0.0
        self.current_imu.angular_velocity.y = 0.0
        self.current_imu.angular_velocity.z = 0.0

        # Linear Acceleration (m/s^2)
        self.current_imu.linear_acceleration.x = 0.0
        self.current_imu.linear_acceleration.y = 0.0
        self.current_imu.linear_acceleration.z = 9.81

        self.current_imu_pub.publish(self.current_imu)

    def publish_mock_depth(self):
        current_time = self.get_clock().now()
        depth_simulation = 1.5 + 0.05 * math.sin(current_time.nanoseconds / 1e9)
        self.current_depth.data = float(depth_simulation)

        self.current_depth_pub.publish(self.current_depth)


def main(args=None):
    rclpy.init(args=args)
    node = MockSerial()
    rclpy.spin(node)
    node.destroy_node()
    rclpy.shutdown()


if __name__ == '__main__':
    main()