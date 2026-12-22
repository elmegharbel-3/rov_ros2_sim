import rclpy
from rclpy.node import Node
from geometry_msgs.msg import Wrench
from std_msgs.msg import Float32MultiArray
from std_msgs.msg import UInt16MultiArray
import math
import numpy as np
from rov_control.thruster_model import apisqueen_u2
class TamNode(Node):
    def __init__(self):
        super().__init__("tam_node")

        self.desired_wrench_sub = self.create_subscription(
            Wrench,
            'rov/desired_wrench',
            self.desired_wrench_callback,
            10
        )

        self.motors_cmd_pub = self.create_publisher (
            Float32MultiArray,
            "rov/motors_cmd",
            10
        )
        self.declare_parameter('ramp_time', 2.0)       # N/s, soft-start slew rate
        self.declare_parameter('wrench_timeout', 0.5)   # s, no message -> command zero
        self.declare_parameter('publish_rate', 50.0)
        self.motor_voltages = [12, 12, 12, 12, 16, 16]
        self.motors = [apisqueen_u2(v) for v in self.motor_voltages]
        self.limits = np.array([m.max_thrust for m in self.motors])
        self.ramp_rates = self.limits / self.get_parameter('ramp_time').value
        self.timeout = self.get_parameter('wrench_timeout').value
        rate = self.get_parameter('publish_rate').value
        self.saturation_groups = [[0, 1, 2, 3], [4, 5]] # based on the actual layou 4(x-y) 2(z)
        self.matrix = np.array([
            # M1     M2     M3     M4     M5     M6
            [ 0.707,   0.707,   0.707,   0.707,   0.0,   0.0],    # Fx Surge
            [-0.707,   0.707,   0.707,  -0.707,   0.0,   0.0],    # Fy Sway
            [ 0.0,   0.0,   0.0,   0.0,   1.0,   1.0],    # Fz Heave
            [ 0.0,   0.0,   0.0,   0.0,  -0.2, 0.2],# Tx Roll
            [ 0.0,   0.0,   0.0,   0.0,   0.0,   0.0],    # Ty Pitch - centered verticals
            [-0.25, 0.25,-0.25, 0.25, 0.0,   0.0],    # Tz Yaw
        ], dtype=np.float64)
        self.motor_dirs = np.array([1, 1, 1, 1, 1, 1])
        self.matrix = self.matrix * self.motor_dirs
        self.motors_n = self.matrix.shape[1]
        rank = np.linalg.matrix_rank(self.matrix)
        self.matrix_pinv = np.linalg.pinv(self.matrix)
        self.tau = np.zeros(6)
        self.last_msg_time = None
        self.last_cmd = np.zeros(self.motors_n)
        self.last_tick = self.get_clock().now()
        self.timed_out = True
        self.timer = self.create_timer(1/rate,self.control_tick) # call it every 1/rate second
    def desired_wrench_callback(self,msg:Wrench):
        self.desired_wrench = Wrench()
        self.wrench_list = Float32MultiArray()
        self.desired_wrench = msg
        self.tau = np.array([
            self.desired_wrench.force.x,
            self.desired_wrench.force.y,
            self.desired_wrench.force.z,
            self.desired_wrench.torque.x, # pitch
            self.desired_wrench.torque.y, # roll
            self.desired_wrench.torque.z, # yaw
        ])
        self.last_msg_time = self.get_clock().now()

    def saturate(self,cmd): 
        for g in self.saturation_groups:
            ratio = np.max(np.abs(cmd[g])/ self.limits[g])
        if ratio > 1.0:
            cmd[g] = cmd[g] / ratio
        return cmd

    def soft_start(self, cmd_target,dt):
        max_step = self.ramp_rates * dt # increas that can be done in (dt) 1/50 seconds
        step = np.clip(cmd_target-self.last_cmd,-max_step,max_step)
        return self.last_cmd + step
    def control_tick(self):
        now = self.get_clock().now()
        dt = (now - self.last_tick).nanoseconds * 1e-9
        self.last_tick = now
        dt = min(dt,0.1)
        if self.last_msg_time is None:
            stale = True
        else:
            age = (now - self.last_msg_time).nanoseconds * 1e-9
            stale = age > self.timeout
        if stale != self.timed_out:
            self.timed_out = stale
            if stale:
                self.get_logger().warn('No wrench received: thrusters are zero')
            else:
                self.get_logger().info('Wrench input restored')
        tau = np.zeros(6) if stale else self.tau
        cmd_target = self.saturate(self.matrix_pinv @ tau)
        cmd_message = self.soft_start(cmd_target,dt)
        self.last_cmd = cmd_message
        pwm_message = [int(m.thrust_to_pwm(x)) for m, x in zip(self.motors, cmd_message)]
        msg_newton_out = Float32MultiArray()
        msg_newton_out.data = cmd_message
        msg_pwm_out = UInt16MultiArray()
        msg_pwm_out.data = pwm_message
        self.motors_cmd_pub.publish(msg_newton_out)
def main(args=None):
    rclpy.init(args=args)
    node = TamNode()
    rclpy.spin(node)
    node.destroy_node()
    rclpy.shutdown()
if __name__ == "__main__":
    main()

