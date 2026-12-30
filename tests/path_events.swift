// Run the native callback classifier without creating a monitor, changing
// interfaces or interrupting the computer's own network.
@main
struct CheckRoutes {
    static func main() {
        var route = RouteEvents()
        precondition(route.pending)
        precondition(route.update(indices: [6, 8], down: false) == 0)
        precondition(!route.pending && !route.offline)
        precondition(route.update(indices: [8, 6], down: false) == 4)
        precondition(route.update(indices: [8, 6], down: false) == 4)
        precondition(route.update(indices: [8], down: false) == 4)
        precondition(route.update(indices: [15], down: false) == 20)
        precondition(route.update(indices: [], down: true) == 20)
        precondition(route.offline)
        precondition(route.update(indices: [], down: false) == 4)
        precondition(!route.offline)
        precondition(route.update(indices: [10], down: false) == 4)
        var cold = RouteEvents()
        precondition(cold.update(indices: [], down: true) == 0)
        precondition(cold.offline && !cold.pending)
        print("Route notifications preserve soft changes, interface replacement and disconnection")
    }
}
